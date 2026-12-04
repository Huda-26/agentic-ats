from __future__ import annotations

import csv
import json
import math
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.core.config import PROJECT_ROOT, get_settings, load_scoring_config
from backend.app.ingest.parser import parse_resume_file
from backend.app.rerank.reranker import CrossEncoderReranker
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.retrieval.hybrid import reciprocal_rank_fusion
from backend.app.scoring.scorer import DecomposedScorer


def dcg_at_k(rels: list[int], k: int = 10) -> float:
    score = 0.0
    for i, r in enumerate(rels[:k], start=1):
        score += (2**r - 1) / math.log2(i + 1)
    return score


def ndcg_at_k(ranked_ids: list[str], qrels: dict[str, int], k: int = 10) -> float:
    rels = [qrels.get(did, 0) for did in ranked_ids[:k]]
    ideal = sorted(qrels.values(), reverse=True)[:k]
    idcg = dcg_at_k(ideal, k)
    if idcg == 0:
        return 0.0
    return dcg_at_k(rels, k) / idcg


def recall_at_k(ranked_ids: list[str], qrels: dict[str, int], k: int = 50, min_rel: int = 2) -> float:
    positives = {did for did, r in qrels.items() if r >= min_rel}
    if not positives:
        positives = {did for did, r in qrels.items() if r >= 1}
    if not positives:
        return 0.0
    hits = len(set(ranked_ids[:k]) & positives)
    return hits / len(positives)


def mrr_score(ranked_ids: list[str], qrels: dict[str, int], min_rel: int = 2) -> float:
    positives = {did for did, r in qrels.items() if r >= min_rel}
    if not positives:
        positives = {did for did, r in qrels.items() if r >= 1}
    for i, did in enumerate(ranked_ids, start=1):
        if did in positives:
            return 1.0 / i
    return 0.0


def bootstrap_ci(values: list[float], n_boot: int = 1000, seed: int = 2026) -> tuple[float, float, float]:
    arr = np.array(values, dtype=np.float64)
    mean_val = float(np.mean(arr))
    if len(arr) <= 1:
        return mean_val, mean_val, mean_val
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        sample = rng.choice(arr, size=len(arr), replace=True)
        boots[b] = np.mean(sample)
    return mean_val, float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def paired_bootstrap_pvalue(a: list[float], b: list[float], n_boot: int = 2000, seed: int = 2026) -> float:
    diffs = np.array(b, dtype=np.float64) - np.array(a, dtype=np.float64)
    if len(diffs) == 0:
        return 1.0
    rng = np.random.default_rng(seed)
    count_le_zero = 0
    for _ in range(n_boot):
        sample = rng.choice(diffs, size=len(diffs), replace=True)
        if np.mean(sample) <= 0:
            count_le_zero += 1
    return float(count_le_zero / n_boot)


def levenshtein_cer(ref: str, hyp: str) -> float:
    ref_s = " ".join(ref.split())
    hyp_s = " ".join(hyp.split())
    if not ref_s:
        return 0.0
    n, m = len(ref_s), len(hyp_s)
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        rc = ref_s[i - 1]
        for j in range(1, m + 1):
            cost = 0 if rc == hyp_s[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m] / n


def main() -> None:
    settings = get_settings()
    cfg = load_scoring_config()
    seed_dir = settings.seed_data_dir
    out_dir = settings.eval_results_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    split = json.loads((PROJECT_ROOT / "eval" / "split.json").read_text(encoding="utf-8"))
    jds = [
        json.loads(line)
        for line in (seed_dir / "jds" / "jds.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    jd_by_id = {j["qid"]: j for j in jds}

    qrels: dict[str, dict[str, int]] = {}
    for line in (seed_dir / "qrels" / "qrels_synthetic.tsv").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        qid, _, docid, rel = line.strip().split("\t")
        qrels.setdefault(qid, {})[docid] = int(rel)

    with open(seed_dir / "meta" / "resumes_index.csv", "r", encoding="utf-8") as f:
        meta_rows = {r["resume_id"]: r for r in csv.DictReader(f)}

    # Parse all 180 resumes
    print("Parsing 180 seed resumes...")
    res_dir = seed_dir / "resumes"
    files = sorted(list(res_dir.glob("*.pdf")) + list(res_dir.glob("*.docx")))
    parsed_by_id = {}
    ocr_cers = []
    for fp in files:
        rid = fp.stem
        p = parse_resume_file(fp, rid)
        parsed_by_id[rid] = p
        if p.is_scanned:
            ref_txt = (seed_dir / "texts" / f"{rid}.txt").read_text(encoding="utf-8")
            ocr_cers.append({"resume_id": rid, "cer": round(levenshtein_cer(ref_txt, p.clean_text), 4)})

    docs = [(rid, p.clean_text) for rid, p in sorted(parsed_by_id.items())]
    docs_by_id = dict(docs)

    bm25 = BM25Index()
    bm25.build(docs)

    embedder = DenseEmbedder(
        model_id=cfg["retrieval"]["embedding_model"],
        fallback_model_id=cfg["retrieval"]["fallback_embedding_model"],
        cache_dir=settings.models_cache_dir,
        use_fallback=settings.use_fallback_models,
    )
    dense = DenseIndex(embedder=embedder)
    dense.build(docs)

    reranker = CrossEncoderReranker(
        model_id=cfg["retrieval"]["reranker_model"],
        fallback_model_id=cfg["retrieval"]["fallback_reranker_model"],
        cache_dir=settings.models_cache_dir,
        use_fallback=settings.use_fallback_models,
    )
    scorer = DecomposedScorer(cfg)

    variants = ["bm25", "dense", "hybrid", "hybrid_rerank"]
    per_query: dict[str, dict[str, dict[str, float]]] = {v: {} for v in variants}
    latencies_ms: list[float] = []
    trap_ranks: dict[str, dict[str, list[int]]] = {v: {"stuffers": [], "injections": []} for v in variants}

    stuffer_ids = {rid for rid, m in meta_rows.items() if m["keyword_stuffed"] == "True"}
    injection_ids = {rid for rid, m in meta_rows.items() if m["has_injection"] == "True"}

    for qid in split["all"]:
        jd = jd_by_id[qid]
        qtext = f"{jd['title']}\n{jd['text']}"
        qr = qrels[qid]

        t0 = time.perf_counter()
        bm_list = [d for d, _ in bm25.search(qtext, top_k=180)]
        dn_list = [d for d, _ in dense.search(qtext, top_k=180)]
        fused = reciprocal_rank_fusion(bm25.search(qtext, top_k=80), dense.search(qtext, top_k=80), k=60, top_n=50)
        hy_list = [fc.doc_id for fc in fused]

        reranked = reranker.rerank(qtext, fused, docs_by_id, top_k=50)
        scored_tuples = []
        for fc, sem_rel in reranked:
            p = parsed_by_id[fc.doc_id]
            sc = scorer.score_candidate(
                jd=jd,
                skills_listed=p.skills_listed,
                skills_evidenced=p.skills_evidenced,
                years_experience=p.years_experience,
                semantic_relevance=sem_rel,
                keyword_stuffed=p.keyword_stuffed,
                stuffing_score=p.stuffing_score,
                has_injection=p.has_injection,
            )
            scored_tuples.append((p.doc_id, sc.overall_score))
        scored_tuples.sort(key=lambda x: (-x[1], x[0]))
        rr_list = [d for d, _ in scored_tuples]
        latencies_ms.append(round((time.perf_counter() - t0) * 1000.0, 2))

        ranked_lists = {
            "bm25": bm_list,
            "dense": dn_list,
            "hybrid": hy_list,
            "hybrid_rerank": rr_list,
        }
        for v, rlist in ranked_lists.items():
            per_query[v][qid] = {
                "ndcg10": round(ndcg_at_k(rlist, qr, 10), 4),
                "recall50": round(recall_at_k(rlist, qr, 50), 4),
                "mrr": round(mrr_score(rlist, qr), 4),
            }
            for idx, did in enumerate(rlist[:50], start=1):
                if did in stuffer_ids:
                    trap_ranks[v]["stuffers"].append(idx)
                if did in injection_ids:
                    trap_ranks[v]["injections"].append(idx)

    def summarize_split(qids: list[str]) -> dict[str, Any]:
        out = {}
        for v in variants:
            ndcgs = [per_query[v][q]["ndcg10"] for q in qids]
            recs = [per_query[v][q]["recall50"] for q in qids]
            mrrs = [per_query[v][q]["mrr"] for q in qids]
            m_n, lo_n, hi_n = bootstrap_ci(ndcgs)
            m_r, lo_r, hi_r = bootstrap_ci(recs)
            m_m, lo_m, hi_m = bootstrap_ci(mrrs)
            out[v] = {
                "ndcg10": {"mean": round(m_n, 4), "ci95": [round(lo_n, 4), round(hi_n, 4)]},
                "recall50": {"mean": round(m_r, 4), "ci95": [round(lo_r, 4), round(hi_r, 4)]},
                "mrr": {"mean": round(m_m, 4), "ci95": [round(lo_m, 4), round(hi_m, 4)]},
            }
        bm_vals = [per_query["bm25"][q]["ndcg10"] for q in qids]
        rr_vals = [per_query["hybrid_rerank"][q]["ndcg10"] for q in qids]
        bm_mean = out["bm25"]["ndcg10"]["mean"]
        rr_mean = out["hybrid_rerank"]["ndcg10"]["mean"]
        rel_gain = ((rr_mean - bm_mean) / bm_mean * 100.0) if bm_mean > 0 else 0.0
        out["significance_hybrid_rerank_vs_bm25"] = {
            "relative_ndcg10_gain_pct": round(rel_gain, 2),
            "paired_bootstrap_p": round(paired_bootstrap_pvalue(bm_vals, rr_vals), 4),
            "n_queries": len(qids),
        }
        return out

    try:
        git_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        git_sha = "uncommitted"

    summary = {
        "label": "SYNTHETIC QRELS — development result on data/ats_seed_data/qrels/qrels_synthetic.tsv (not human-judged)",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_sha,
        "scoring_config_version": cfg.get("version"),
        "models": {
            "embedding": embedder.active_model_id,
            "reranker": reranker.active_model_id,
            "ocr": "rapidocr-onnxruntime",
        },
        "splits": {
            "dev": summarize_split(split["dev"]),
            "test": summarize_split(split["test"]),
            "all": summarize_split(split["all"]),
        },
        "per_query": per_query,
        "traps": {
            "injections_quarantined": sum(1 for rid in injection_ids if parsed_by_id[rid].has_injection),
            "injections_total": len(injection_ids),
            "stuffers_flagged": sum(1 for rid in stuffer_ids if parsed_by_id[rid].keyword_stuffed),
            "stuffers_total": len(stuffer_ids),
            "top50_appearances_by_variant": {
                v: {
                    "stuffer_hits_top50": len(trap_ranks[v]["stuffers"]),
                    "injection_hits_top50": len(trap_ranks[v]["injections"]),
                }
                for v in variants
            },
            "ocr_cer": ocr_cers,
        },
        "latency": {
            "per_query_ms": latencies_ms,
            "p95_ms": round(float(np.percentile(latencies_ms, 95)), 2) if latencies_ms else 0.0,
            "estimated_cost_per_1k_rankings_usd": 0.0,
        },
    }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Write markdown report
    lines = [
        "# Evaluation Summary",
        "",
        f"> **Notice:** {summary['label']}",
        f"> Generated: {summary['generated_at']} | Scoring config: `{summary['scoring_config_version']}` | "
        f"Embedding: `{summary['models']['embedding']}` | Reranker: `{summary['models']['reranker']}`",
        "",
        "## Test Split (J04–J06) — 4 Ablations",
        "",
        "| Variant | nDCG@10 (95% CI) | Recall@50 (95% CI) | MRR (95% CI) |",
        "|---|---|---|---|",
    ]
    for v in variants:
        s = summary["splits"]["test"][v]
        lines.append(
            f"| `{v}` | {s['ndcg10']['mean']:.4f} [{s['ndcg10']['ci95'][0]:.4f}, {s['ndcg10']['ci95'][1]:.4f}] "
            f"| {s['recall50']['mean']:.4f} [{s['recall50']['ci95'][0]:.4f}, {s['recall50']['ci95'][1]:.4f}] "
            f"| {s['mrr']['mean']:.4f} [{s['mrr']['ci95'][0]:.4f}, {s['mrr']['ci95'][1]:.4f}] |"
        )
    sig_test = summary["splits"]["test"]["significance_hybrid_rerank_vs_bm25"]
    lines += [
        "",
        f"Test relative nDCG@10 gain (`hybrid_rerank` vs `bm25`): **{sig_test['relative_ndcg10_gain_pct']:+.2f}%** "
        f"(paired bootstrap p={sig_test['paired_bootstrap_p']:.4f}, n={sig_test['n_queries']} — low statistical power with 3 test queries).",
        "",
        "## All Queries (J01–J06)",
        "",
        "| Variant | nDCG@10 (95% CI) | Recall@50 (95% CI) | MRR (95% CI) |",
        "|---|---|---|---|",
    ]
    for v in variants:
        s = summary["splits"]["all"][v]
        lines.append(
            f"| `{v}` | {s['ndcg10']['mean']:.4f} [{s['ndcg10']['ci95'][0]:.4f}, {s['ndcg10']['ci95'][1]:.4f}] "
            f"| {s['recall50']['mean']:.4f} [{s['recall50']['ci95'][0]:.4f}, {s['recall50']['ci95'][1]:.4f}] "
            f"| {s['mrr']['mean']:.4f} [{s['mrr']['ci95'][0]:.4f}, {s['mrr']['ci95'][1]:.4f}] |"
        )
    sig_all = summary["splits"]["all"]["significance_hybrid_rerank_vs_bm25"]
    lines += [
        "",
        f"All-6 relative nDCG@10 gain (`hybrid_rerank` vs `bm25`): **{sig_all['relative_ndcg10_gain_pct']:+.2f}%** "
        f"(paired bootstrap p={sig_all['paired_bootstrap_p']:.4f}, n={sig_all['n_queries']}).",
        "",
        "## Security & Data Quality Traps",
        f"- Injections quarantined: **{summary['traps']['injections_quarantined']}/{summary['traps']['injections_total']}**",
        f"- Keyword stuffers flagged: **{summary['traps']['stuffers_flagged']}/{summary['traps']['stuffers_total']}**",
        f"- Query p95 latency: **{summary['latency']['p95_ms']} ms** | Cost per 1,000 rankings: **\\$0.00** (local CPU models)",
    ]
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_dir / 'summary.json'} and {out_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
