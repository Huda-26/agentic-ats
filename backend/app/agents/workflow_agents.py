from __future__ import annotations

import json
import math
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.core.config import get_settings, load_scoring_config
from backend.app.db.models import FairnessAuditRecord, HumanQrel, Job, RankedCandidate, RankingRun, Resume, User
from backend.app.ingest.normalizer import get_skill_normalizer
from backend.app.llm.router import LLMRouter
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.retrieval.hybrid import reciprocal_rank_fusion
from backend.app.scoring.scorer import DecomposedScorer


class TalentSearchAgent:
    """
    Natural-language talent search (PeopleGPT style): parses plain-English queries into
    structured skill/years/integrity filters and runs hybrid BM25 + Dense retrieval.
    """

    name = "TalentSearchAgent"

    def search(self, db: Session, *, query: str, org_id: str, limit: int = 20) -> dict[str, Any]:
        normalizer = get_skill_normalizer()

        def _fallback_parse() -> dict[str, Any]:
            matched = normalizer.extract_from_text(query)
            skills: list[str] = []
            for m in matched:
                if m.canonical not in skills:
                    skills.append(m.canonical)
            yr_m = re.search(r"(\d+)\+?\s*(?:yrs?|years?)", query, re.IGNORECASE)
            min_years = float(yr_m.group(1)) if yr_m else 0.0
            exclude_stuffed = bool(re.search(r"(exclude|no|without)\s+stuff", query, re.IGNORECASE))
            exclude_injection = bool(re.search(r"(exclude|no|without|clean)\s+inject", query, re.IGNORECASE))
            return {
                "skills": skills,
                "min_years": min_years,
                "exclude_stuffed": exclude_stuffed,
                "exclude_injection": exclude_injection,
                "semantic_query": query,
            }

        parsed_resp = LLMRouter().generate_json(
            db,
            task_name="nl_talent_search",
            system_prompt=(
                "Parse the recruiter's natural-language candidate search query into JSON filters: "
                "{skills: [str], min_years: float, exclude_stuffed: bool, exclude_injection: bool, semantic_query: str}."
            ),
            evidence_payload={"query": query},
            fallback_builder=_fallback_parse,
        )
        flt = parsed_resp.content
        target_skills = [normalizer.normalize_term(s) or s for s in (flt.get("skills") or [])]
        min_years = float(flt.get("min_years") or 0.0)
        exclude_stuffed = bool(flt.get("exclude_stuffed", False))
        exclude_injection = bool(flt.get("exclude_injection", False))

        resumes = db.execute(select(Resume).where(Resume.org_id == org_id)).scalars().all()
        if not resumes:
            return {"query": query, "parsed_filters": flt, "results": [], "model_id_used": parsed_resp.model_id}

        docs = [(r.id, r.masked_text) for r in resumes]
        allowed_ids = {r.id for r in resumes}
        settings = get_settings()
        cfg = load_scoring_config()["retrieval"]

        bm25 = BM25Index(version="bm25-v1.0.0")
        bm25_path = settings.indexes_dir / "bm25.json"
        if bm25_path.exists():
            bm25 = BM25Index.load(bm25_path)
            if set(bm25.doc_ids) != allowed_ids:
                bm25.build(docs)
                bm25.save(bm25_path)
        else:
            bm25.build(docs)
            bm25.save(bm25_path)

        embedder = DenseEmbedder(
            model_id=cfg["embedding_model"],
            fallback_model_id=cfg["fallback_embedding_model"],
            cache_dir=settings.models_cache_dir,
            use_fallback=settings.use_fallback_models,
        )
        dense_meta = settings.indexes_dir / "dense_meta.json"
        if dense_meta.exists():
            dense = DenseIndex.load(settings.indexes_dir, embedder)
            if dense.sync_incremental(docs):
                dense.save(settings.indexes_dir)
        else:
            dense = DenseIndex(embedder=embedder)
            dense.build(docs)
            dense.save(settings.indexes_dir)

        bm25_hits = bm25.search(query, top_k=60, allowed_ids=allowed_ids)
        dense_hits = dense.search(query, top_k=60, allowed_ids=allowed_ids)
        fused = reciprocal_rank_fusion(bm25_hits, dense_hits, k=60, top_n=len(resumes))
        rrf_scores = {f.doc_id: f.rrf_score for f in fused}
        max_rrf = max(rrf_scores.values()) if rrf_scores else 1.0

        hits: list[dict[str, Any]] = []
        for r in resumes:
            if r.years_experience < min_years:
                continue
            if exclude_stuffed and r.keyword_stuffed:
                continue
            if exclude_injection and r.has_injection:
                continue

            ev = set(json.loads(r.skills_evidenced_json or "[]"))
            all_sk = set(json.loads(r.skills_all_json or "[]"))
            if target_skills:
                ev_hits = [s for s in target_skills if s in ev]
                any_hits = [s for s in target_skills if s in all_sk]
                if not any_hits:
                    continue
                skill_match = (len(ev_hits) + 0.5 * (len(any_hits) - len(ev_hits))) / len(target_skills)
            else:
                ev_hits = []
                any_hits = []
                skill_match = 0.5

            norm_rrf = rrf_scores.get(r.id, 0.0) / max(max_rrf, 1e-6)
            combined = round(0.65 * skill_match + 0.35 * norm_rrf, 4)
            # Extract first relevant snippet line
            snippet = ""
            for line in (r.masked_text or "").splitlines():
                if any(s.lower() in line.lower() for s in (target_skills or [query.split()[0]])):
                    snippet = line.strip()[:160]
                    break

            hits.append(
                {
                    "resume_id": r.id,
                    "display_name": f"Candidate {r.id}",
                    "filename": r.filename,
                    "years_experience": r.years_experience,
                    "match_score": combined,
                    "matched_skills": any_hits,
                    "evidenced_skills": sorted(list(ev))[:8],
                    "has_injection": r.has_injection,
                    "keyword_stuffed": r.keyword_stuffed,
                    "is_scanned": r.is_scanned,
                    "snippet": snippet or (r.summary[:140] if r.summary else ""),
                }
            )

        hits.sort(key=lambda x: (-x["match_score"], -x["years_experience"], x["resume_id"]))
        return {
            "query": query,
            "parsed_filters": {
                "skills": target_skills,
                "min_years": min_years,
                "exclude_stuffed": exclude_stuffed,
                "exclude_injection": exclude_injection,
            },
            "model_id_used": parsed_resp.model_id,
            "total_matches": len(hits),
            "results": hits[:limit],
        }


def _spearman_rank_corr(ranks_a: list[int], ranks_b: list[int]) -> float:
    n = len(ranks_a)
    if n < 2:
        return 1.0
    d_sq = sum((a - b) ** 2 for a, b in zip(ranks_a, ranks_b))
    return round(1.0 - (6.0 * d_sq) / (n * (n * n - 1)), 4)


def _kendall_tau(ranks_a: list[int], ranks_b: list[int]) -> float:
    n = len(ranks_a)
    if n < 2:
        return 1.0
    concordant = 0
    discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            s1 = ranks_a[i] - ranks_a[j]
            s2 = ranks_b[i] - ranks_b[j]
            prod = s1 * s2
            if prod > 0:
                concordant += 1
            elif prod < 0:
                discordant += 1
    denom = n * (n - 1) / 2
    return round((concordant - discordant) / denom, 4)


class FairnessAuditAgent:
    """
    Runs paired blind_mode=True vs. blind_mode=False ranking audits for a job to measure
    algorithmic drift when PII (names/emails/locations) is masked vs. visible.
    """

    name = "FairnessAuditAgent"

    def run(self, db: Session, *, job: Job, actor: User) -> dict[str, Any]:
        resumes = db.execute(select(Resume).where(Resume.org_id == job.org_id)).scalars().all()
        if len(resumes) < 2:
            raise ValueError("Need at least 2 resumes to execute fairness audit")

        cfg = load_scoring_config()
        ret_cfg = cfg["retrieval"]
        settings = get_settings()
        query_text = f"{job.title}\n{job.raw_text}"
        allowed_ids = {r.id for r in resumes}
        by_id = {r.id: r for r in resumes}

        embedder = DenseEmbedder(
            model_id=ret_cfg["embedding_model"],
            fallback_model_id=ret_cfg["fallback_embedding_model"],
            cache_dir=settings.models_cache_dir,
            use_fallback=settings.use_fallback_models,
        )

        # Load cached dense index to select top-35 candidate pool cleanly without re-embedding all resumes twice
        masked_docs = [(r.id, r.masked_text) for r in resumes]
        bm25_pool = BM25Index(version="bm25-fairness")
        bm25_pool.build(masked_docs)
        dense_meta = settings.indexes_dir / "dense_meta.json"
        if dense_meta.exists():
            dense_pool = DenseIndex.load(settings.indexes_dir, embedder)
            if dense_pool.sync_incremental(masked_docs):
                dense_pool.save(settings.indexes_dir)
        else:
            dense_pool = DenseIndex(embedder=embedder)
            dense_pool.build(masked_docs)

        b_pool = bm25_pool.search(query_text, top_k=min(40, len(resumes)), allowed_ids=allowed_ids)
        d_pool = dense_pool.search(query_text, top_k=min(40, len(resumes)), allowed_ids=allowed_ids)
        fused_pool = reciprocal_rank_fusion(b_pool, d_pool, k=60, top_n=min(30, len(resumes)))
        pool_resumes = [by_id[fc.doc_id] for fc in fused_pool if fc.doc_id in by_id]
        pool_ids = {r.id for r in pool_resumes}

        def _rank_variant(blind: bool) -> list[dict[str, Any]]:
            docs = [(r.id, r.masked_text if blind else r.clean_text) for r in pool_resumes]
            bm25 = BM25Index(version="bm25-fairness-pool")
            bm25.build(docs)
            dense = DenseIndex(embedder=embedder)
            dense.build(docs)
            b_hits = bm25.search(query_text, top_k=len(pool_resumes), allowed_ids=pool_ids)
            d_hits = dense.search(query_text, top_k=len(pool_resumes), allowed_ids=pool_ids)
            fused = reciprocal_rank_fusion(b_hits, d_hits, k=60, top_n=len(pool_resumes))
            max_rrf = max((f.rrf_score for f in fused), default=1.0) or 1.0

            scorer = DecomposedScorer(cfg)
            jd_dict = {
                "title": job.title,
                "min_years": job.min_years,
                "must_have_groups": json.loads(job.must_have_groups_json or "[]"),
                "nice_to_have": json.loads(job.nice_to_have_json or "[]"),
                "text": job.raw_text,
            }
            ranked: list[dict[str, Any]] = []
            for fc in fused:
                r = by_id[fc.doc_id]
                sem = min(1.0, fc.rrf_score / max_rrf)
                sc = scorer.score_candidate(
                    jd=jd_dict,
                    skills_listed=json.loads(r.skills_listed_json or "[]"),
                    skills_evidenced=json.loads(r.skills_evidenced_json or "[]"),
                    years_experience=r.years_experience,
                    semantic_relevance=sem,
                    keyword_stuffed=r.keyword_stuffed,
                    stuffing_score=r.stuffing_score,
                    has_injection=r.has_injection,
                )
                ranked.append({"resume_id": r.id, "score": sc.overall_score})
            ranked.sort(key=lambda x: (-x["score"], x["resume_id"]))
            for idx, item in enumerate(ranked, start=1):
                item["rank"] = idx
            return ranked

        blind_list = _rank_variant(True)
        std_list = _rank_variant(False)

        blind_ranks = {x["resume_id"]: x["rank"] for x in blind_list}
        std_ranks = {x["resume_id"]: x["rank"] for x in std_list}
        common_ids = [rid for rid in blind_ranks if rid in std_ranks]

        vec_b = [blind_ranks[rid] for rid in common_ids]
        vec_s = [std_ranks[rid] for rid in common_ids]
        rho = _spearman_rank_corr(vec_b, vec_s)
        tau = _kendall_tau(vec_b, vec_s)

        top10_b = {x["resume_id"] for x in blind_list[:10]}
        top10_s = {x["resume_id"] for x in std_list[:10]}
        top10_overlap = round(len(top10_b & top10_s) / max(min(10, len(common_ids)), 1), 4)

        shifts: list[dict[str, Any]] = []
        max_shift = 0
        for rid in common_ids:
            diff = abs(blind_ranks[rid] - std_ranks[rid])
            if diff > max_shift:
                max_shift = diff
            if diff >= 3:
                shifts.append(
                    {
                        "resume_id": rid,
                        "blind_rank": blind_ranks[rid],
                        "standard_rank": std_ranks[rid],
                        "shift": blind_ranks[rid] - std_ranks[rid],
                    }
                )
        shifts.sort(key=lambda x: -abs(x["shift"]))

        status = "pass" if (rho >= 0.85 and top10_overlap >= 0.8) else "review_recommended"
        summary = (
            f"Blind vs. Standard rank correlation Spearman rho={rho:.3f}, Kendall tau={tau:.3f}, "
            f"Top-10 parity={top10_overlap * 100:.0f}% (max shift {max_shift} positions)."
        )

        rec = FairnessAuditRecord(
            id=f"fair_{uuid.uuid4().hex[:12]}",
            job_id=job.id,
            spearman_rho=rho,
            kendall_tau=tau,
            top10_overlap=top10_overlap,
            max_rank_shift=max_shift,
            flagged_shifts_json=json.dumps(shifts[:10]),
            status=status,
            summary=summary,
            audited_by=actor.username,
            org_id=actor.org_id,
        )
        db.add(rec)
        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="fairness_audit_executed",
            resource_type="job",
            resource_id=job.id,
            after_state={"spearman_rho": rho, "top10_overlap": top10_overlap, "status": status},
        )
        db.commit()
        db.refresh(rec)

        return {
            "id": rec.id,
            "job_id": rec.job_id,
            "spearman_rho": rec.spearman_rho,
            "kendall_tau": rec.kendall_tau,
            "top10_overlap": rec.top10_overlap,
            "max_rank_shift": rec.max_rank_shift,
            "flagged_shifts": shifts[:10],
            "status": rec.status,
            "summary": rec.summary,
            "created_at": rec.created_at.isoformat(),
        }


def simulate_what_if_ranking(
    db: Session,
    *,
    run: RankingRun,
    job: Job,
    weights_override: dict[str, float] | None,
    relaxed_must_have_groups: list[list[str]] | None,
    additional_nice_to_have: list[str] | None,
    min_years_override: float | None,
) -> dict[str, Any]:
    """Re-scores candidates in memory without mutating persisted ranking runs."""
    cfg = load_scoring_config()
    custom_cfg = {
        **cfg,
        "weights": {**cfg["weights"], **(weights_override or {})},
    }
    w_sum = sum(custom_cfg["weights"].values()) or 1.0
    custom_cfg["weights"] = {k: round(v / w_sum, 4) for k, v in custom_cfg["weights"].items()}

    scorer = DecomposedScorer(custom_cfg)
    rcs = (
        db.execute(select(RankedCandidate).where(RankedCandidate.run_id == run.id).order_by(RankedCandidate.rank.asc()))
        .scalars()
        .all()
    )
    res_map = {r.id: r for r in db.execute(select(Resume).where(Resume.org_id == run.org_id)).scalars().all()}

    base_must = json.loads(job.must_have_groups_json or "[]")
    base_nice = json.loads(job.nice_to_have_json or "[]")
    jd_sim = {
        "title": job.title,
        "min_years": min_years_override if min_years_override is not None else job.min_years,
        "must_have_groups": relaxed_must_have_groups if relaxed_must_have_groups is not None else base_must,
        "nice_to_have": list(dict.fromkeys(base_nice + (additional_nice_to_have or []))),
        "text": job.raw_text,
    }

    sim_items: list[dict[str, Any]] = []
    for rc in rcs:
        r = res_map.get(rc.resume_id)
        if not r:
            continue
        old_sub = json.loads(rc.subscores_json)
        sc = scorer.score_candidate(
            jd=jd_sim,
            skills_listed=json.loads(r.skills_listed_json or "[]"),
            skills_evidenced=json.loads(r.skills_evidenced_json or "[]"),
            years_experience=r.years_experience,
            semantic_relevance=float(old_sub.get("semantic_relevance", 0.5)),
            keyword_stuffed=r.keyword_stuffed,
            stuffing_score=r.stuffing_score,
            has_injection=r.has_injection,
        )
        old_flags = json.loads(rc.flags_json or "{}")
        sim_items.append(
            {
                "resume_id": r.id,
                "display_name": f"Candidate {r.id}" if run.blind_mode else (r.name or r.id),
                "old_rank": rc.rank,
                "old_score": rc.overall_score,
                "new_score": sc.overall_score,
                "unlocked_from_cap": bool(old_flags.get("must_have_capped") and not sc.must_have_capped),
                "new_gaps": sc.must_have_gaps,
            }
        )

    sim_items.sort(key=lambda x: (-x["new_score"], x["resume_id"]))
    for idx, item in enumerate(sim_items, start=1):
        item["new_rank"] = idx
        item["rank_delta"] = item["old_rank"] - idx
        item["score_delta_pct"] = round((item["new_score"] - item["old_score"]) * 100.0, 1)

    return {
        "run_id": run.id,
        "job_id": job.id,
        "normalized_weights": custom_cfg["weights"],
        "unlocked_count": sum(1 for x in sim_items if x["unlocked_from_cap"]),
        "candidates": sim_items[:25],
    }


def compute_human_qrel_metrics(db: Session, *, org_id: str) -> dict[str, Any]:
    """Compute live nDCG@10, Recall@50, and MRR against recruiter-submitted HumanQrel grades."""
    qrels = db.execute(select(HumanQrel).where(HumanQrel.org_id == org_id)).scalars().all()
    if not qrels:
        return {"available": False, "total_judgments": 0, "jobs_evaluated": 0}

    by_job: dict[str, dict[str, int]] = {}
    for q in qrels:
        by_job.setdefault(q.job_id, {})[q.resume_id] = q.label

    ndcgs: list[float] = []
    recalls: list[float] = []
    mrrs: list[float] = []

    for job_id, rel_map in by_job.items():
        latest_run = (
            db.execute(
                select(RankingRun)
                .where(RankingRun.job_id == job_id, RankingRun.status == "COMPLETED")
                .order_by(RankingRun.created_at.desc())
            )
            .scalars()
            .first()
        )
        if not latest_run:
            continue
        ranked = (
            db.execute(
                select(RankedCandidate)
                .where(RankedCandidate.run_id == latest_run.id)
                .order_by(RankedCandidate.rank.asc())
            )
            .scalars()
            .all()
        )
        ranked_ids = [r.resume_id for r in ranked]
        positives = {rid for rid, lbl in rel_map.items() if lbl >= 2}
        if positives:
            hits50 = sum(1 for rid in ranked_ids[:50] if rid in positives)
            recalls.append(hits50 / len(positives))
            rr = 0.0
            for i, rid in enumerate(ranked_ids, start=1):
                if rid in positives:
                    rr = 1.0 / i
                    break
            mrrs.append(rr)

        dcg = sum((2 ** rel_map.get(rid, 0) - 1) / math.log2(i + 2) for i, rid in enumerate(ranked_ids[:10]))
        ideal = sorted(rel_map.values(), reverse=True)[:10]
        idcg = sum((2 ** rel - 1) / math.log2(i + 2) for i, rel in enumerate(ideal))
        ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

    return {
        "available": len(ndcgs) > 0,
        "total_judgments": len(qrels),
        "jobs_evaluated": len(ndcgs),
        "ndcg10_mean": round(sum(ndcgs) / len(ndcgs), 4) if ndcgs else 0.0,
        "recall50_mean": round(sum(recalls) / len(recalls), 4) if recalls else 0.0,
        "mrr_mean": round(sum(mrrs) / len(mrrs), 4) if mrrs else 0.0,
    }
