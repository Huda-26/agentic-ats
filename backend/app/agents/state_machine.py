from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings, load_scoring_config
from backend.app.db.models import AgentTrace, Job, RankedCandidate, RankingRun, Resume
from backend.app.ingest.normalizer import get_skill_normalizer
from backend.app.ingest.parser import LineMeta
from backend.app.registry.service import log_model_invocation
from backend.app.rerank.reranker import CrossEncoderReranker
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.retrieval.hybrid import FusedCandidate, reciprocal_rank_fusion
from backend.app.schemas.contracts import CandidateExplanation, ProvenanceSpan
from backend.app.scoring.explainer import build_explanation, verify_explanation_spans
from backend.app.scoring.scorer import DecomposedScorer


class IllegalStateTransitionError(ValueError):
    pass


class ToolPermissionError(PermissionError):
    pass


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "PLANNED": {"JD_EXTRACTED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "JD_EXTRACTED": {"RETRIEVED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "RETRIEVED": {"RANKED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "RANKED": {"CRITIQUED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "CRITIQUED": {"REVISE", "COMPLIANCE_CHECKED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "REVISE": {"RETRIEVED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "COMPLIANCE_CHECKED": {"AWAITING_HUMAN", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"},
    "AWAITING_HUMAN": {"COMPLETED", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "FAILED": set(),
    "FAILED_CAP_EXCEEDED": set(),
    "CANCELLED": set(),
}

TERMINAL_STATES = {"COMPLETED", "FAILED", "FAILED_CAP_EXCEEDED", "CANCELLED"}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    owner: str
    timeout_s: float
    max_retries: int


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "task_registry": ToolSpec("task_registry", "PlannerAgent", 2.0, 0),
    "jd_parser": ToolSpec("jd_parser", "ExtractorAgent", 5.0, 1),
    "skill_taxonomy": ToolSpec("skill_taxonomy", "ExtractorAgent", 2.0, 0),
    "bm25_search": ToolSpec("bm25_search", "RetrieverAgent", 5.0, 1),
    "dense_search": ToolSpec("dense_search", "RetrieverAgent", 10.0, 1),
    "rrf_fusion": ToolSpec("rrf_fusion", "RetrieverAgent", 2.0, 0),
    "cross_encoder_rerank": ToolSpec("cross_encoder_rerank", "RankerAgent", 20.0, 1),
    "decomposed_scorer": ToolSpec("decomposed_scorer", "RankerAgent", 5.0, 0),
    "explanation_builder": ToolSpec("explanation_builder", "RankerAgent", 5.0, 0),
    "span_verifier": ToolSpec("span_verifier", "CriticAgent", 5.0, 0),
    "stuffing_auditor": ToolSpec("stuffing_auditor", "CriticAgent", 2.0, 0),
    "pii_scrubber": ToolSpec("pii_scrubber", "ComplianceAgent", 2.0, 0),
    "policy_guard": ToolSpec("policy_guard", "ComplianceAgent", 2.0, 0),
}


def transition_state(db: Session, run: RankingRun, to_state: str, checkpoint_patch: dict[str, Any] | None = None) -> None:
    cur = run.current_state
    allowed = ALLOWED_TRANSITIONS.get(cur, set())
    if to_state not in allowed:
        raise IllegalStateTransitionError(f"Illegal state transition: {cur} -> {to_state}")
    cp = json.loads(run.checkpoint_json or "{}")
    if checkpoint_patch:
        cp.update(checkpoint_patch)
    run.current_state = to_state
    run.status = to_state
    run.checkpoint_json = json.dumps(cp)
    db.flush()


class BaseAgent:
    name: str = "BaseAgent"
    allowed_tools: tuple[str, ...] = ()

    def call_tool(self, tool_name: str, fn, *args, **kwargs) -> tuple[Any, dict[str, Any]]:
        if tool_name not in self.allowed_tools:
            raise ToolPermissionError(f"Agent '{self.name}' is not permitted to call tool '{tool_name}'")
        if tool_name not in TOOL_REGISTRY:
            raise ToolPermissionError(f"Tool '{tool_name}' not registered")
        t0 = time.perf_counter()
        res = fn(*args, **kwargs)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        return res, {"tool": tool_name, "status": "ok", "latency_ms": lat}


class PlannerAgent(BaseAgent):
    name = "PlannerAgent"
    allowed_tools = ("task_registry",)

    def execute(self, job: Job, run: RankingRun) -> dict[str, Any]:
        plan, tc = self.call_tool(
            "task_registry",
            lambda: {
                "job_id": job.id,
                "steps": ["extract_jd", "retrieve_hybrid", "rerank_score", "critic_verify", "compliance_guard"],
                "max_iterations": run.max_iterations,
                "max_wall_time_s": run.max_wall_time_s,
                "max_tokens": run.max_tokens,
            },
        )
        return {"output": plan, "tool_calls": [tc], "model_ids": [], "tokens": 120}


class ExtractorAgent(BaseAgent):
    name = "ExtractorAgent"
    allowed_tools = ("jd_parser", "skill_taxonomy")

    def execute(self, db: Session, job: Job) -> dict[str, Any]:
        normalizer = get_skill_normalizer()
        must_groups = json.loads(job.must_have_groups_json or "[]")
        nice_to_have = json.loads(job.nice_to_have_json or "[]")
        min_years = job.min_years

        def _extract():
            raw = job.raw_text or job.title
            if not must_groups:
                matches = normalizer.extract_from_text(raw)
                unique = []
                for m in matches:
                    if m.canonical not in unique:
                        unique.append(m.canonical)
                inferred_must = [[s] for s in unique[:5]]
                inferred_nice = unique[5:10]
            else:
                inferred_must = must_groups
                inferred_nice = nice_to_have

            yr_m = re.search(r"(\d+)\+?\s*years?", raw, re.IGNORECASE)
            inferred_years = float(yr_m.group(1)) if (min_years == 0 and yr_m) else min_years

            prov = []
            for grp in inferred_must:
                for sk in grp:
                    idx = raw.lower().find(sk.lower())
                    if idx >= 0:
                        prov.append({"skill": sk, "char_start": idx, "char_end": idx + len(sk), "text": raw[idx : idx + len(sk)]})
                        break
            return inferred_must, inferred_nice, inferred_years, prov

        (m_groups, n_have, m_years, prov), tc1 = self.call_tool("jd_parser", _extract)
        _, tc2 = self.call_tool("skill_taxonomy", lambda: normalizer.version)

        job.must_have_groups_json = json.dumps(m_groups)
        job.nice_to_have_json = json.dumps(n_have)
        job.min_years = m_years
        job.criteria_provenance_json = json.dumps(prov)
        db.flush()

        return {
            "output": {
                "must_have_groups": m_groups,
                "nice_to_have": n_have,
                "min_years": m_years,
                "provenance_count": len(prov),
            },
            "tool_calls": [tc1, tc2],
            "model_ids": [],
            "tokens": 200,
        }


class RetrieverAgent(BaseAgent):
    name = "RetrieverAgent"
    allowed_tools = ("bm25_search", "dense_search", "rrf_fusion")

    def execute(
        self,
        db: Session,
        job: Job,
        run: RankingRun,
        resumes: list[Resume],
        top_n: int = 50,
    ) -> dict[str, Any]:
        settings = get_settings()
        cfg = load_scoring_config()
        ret_cfg = cfg["retrieval"]
        rrf_k = int(ret_cfg.get("rrf_k", 60))

        docs = [(r.id, r.masked_text if run.blind_mode else r.clean_text) for r in resumes]
        docs_by_id = dict(docs)

        # Build or load indexes cleanly from current corpus
        bm25 = BM25Index(version="bm25-v1.0.0")
        bm25_path = settings.indexes_dir / "bm25.json"
        if bm25_path.exists():
            bm25 = BM25Index.load(bm25_path)
            if set(bm25.doc_ids) != set(docs_by_id.keys()):
                bm25.build(docs)
                bm25.save(bm25_path)
        else:
            bm25.build(docs)
            bm25.save(bm25_path)

        embedder = DenseEmbedder(
            model_id=ret_cfg["embedding_model"],
            fallback_model_id=ret_cfg["fallback_embedding_model"],
            cache_dir=settings.models_cache_dir,
            use_fallback=settings.use_fallback_models,
        )
        dense_meta_path = settings.indexes_dir / "dense_meta.json"
        if dense_meta_path.exists():
            dense = DenseIndex.load(settings.indexes_dir, embedder)
            if dense.model_id != embedder.active_model_id:
                dense = DenseIndex(embedder=embedder)
                dense.build(docs)
                dense.save(settings.indexes_dir)
            elif dense.sync_incremental(docs):
                dense.save(settings.indexes_dir)
        else:
            dense = DenseIndex(embedder=embedder)
            dense.build(docs)
            dense.save(settings.indexes_dir)

        query_text = f"{job.title}\n{job.raw_text}"
        allowed_ids = {r.id for r in resumes}

        bm25_res, tc1 = self.call_tool(
            "bm25_search", bm25.search, query_text, int(ret_cfg.get("bm25_top_k", 80)), allowed_ids
        )
        dense_res, tc2 = self.call_tool(
            "dense_search", dense.search, query_text, int(ret_cfg.get("dense_top_k", 80)), allowed_ids
        )
        if embedder.last_latency_ms is not None:
            log_model_invocation(db, model_id=embedder.active_model_id, task="embedding", latency_ms=embedder.last_latency_ms)

        fused, tc3 = self.call_tool(
            "rrf_fusion", reciprocal_rank_fusion, bm25_res, dense_res, rrf_k, top_n
        )

        return {
            "fused": fused,
            "docs_by_id": docs_by_id,
            "embedding_model_id": embedder.active_model_id,
            "index_version": f"{bm25.version}+{dense.version}",
            "output": {
                "bm25_hits": len(bm25_res),
                "dense_hits": len(dense_res),
                "fused_count": len(fused),
                "embedding_model": embedder.active_model_id,
            },
            "tool_calls": [tc1, tc2, tc3],
            "model_ids": [embedder.active_model_id],
            "tokens": 300,
        }


class RankerAgent(BaseAgent):
    name = "RankerAgent"
    allowed_tools = ("cross_encoder_rerank", "decomposed_scorer", "explanation_builder")

    def execute(
        self,
        db: Session,
        job: Job,
        run: RankingRun,
        fused: list[FusedCandidate],
        docs_by_id: dict[str, str],
        resumes_by_id: dict[str, Resume],
        embedding_model_id: str,
        index_version: str,
    ) -> dict[str, Any]:
        settings = get_settings()
        cfg = load_scoring_config()
        ret_cfg = cfg["retrieval"]

        reranker = CrossEncoderReranker(
            model_id=ret_cfg["reranker_model"],
            fallback_model_id=ret_cfg["fallback_reranker_model"],
            cache_dir=settings.models_cache_dir,
            use_fallback=settings.use_fallback_models,
        )
        query_text = f"{job.title}\n{job.raw_text}"
        reranked, tc1 = self.call_tool(
            "cross_encoder_rerank",
            reranker.rerank,
            query_text,
            fused,
            docs_by_id,
            int(ret_cfg.get("rerank_top_k", 50)),
        )
        if reranker.last_latency_ms is not None:
            log_model_invocation(db, model_id=reranker.active_model_id, task="reranker", latency_ms=reranker.last_latency_ms)

        jd_dict = {
            "title": job.title,
            "min_years": job.min_years,
            "must_have_groups": json.loads(job.must_have_groups_json or "[]"),
            "nice_to_have": json.loads(job.nice_to_have_json or "[]"),
            "text": job.raw_text,
        }
        scorer = DecomposedScorer(cfg)
        model_ids_used = [embedding_model_id, reranker.active_model_id, "deterministic-rubric-scorer-v1"]

        t_sc = time.perf_counter()
        scored_items: list[dict[str, Any]] = []

        def _score_and_explain():
            for fc, sem_rel in reranked:
                res = resumes_by_id.get(fc.doc_id)
                if not res:
                    continue
                if res.is_scanned and "rapidocr-onnxruntime" not in model_ids_used:
                    model_ids_used.append("rapidocr-onnxruntime")

                scored = scorer.score_candidate(
                    jd=jd_dict,
                    skills_listed=json.loads(res.skills_listed_json or "[]"),
                    skills_evidenced=json.loads(res.skills_evidenced_json or "[]"),
                    years_experience=res.years_experience,
                    semantic_relevance=sem_rel,
                    keyword_stuffed=res.keyword_stuffed,
                    stuffing_score=res.stuffing_score,
                    has_injection=res.has_injection,
                )

                raw_metas = json.loads(res.line_metas_json or "[]")
                line_metas = [
                    LineMeta(
                        text=m["text"],
                        page=m["page"],
                        char_start=m["char_start"],
                        char_end=m["char_end"],
                        bbox=m.get("bbox"),
                        extractor=m["extractor"],
                        confidence=m["confidence"],
                    )
                    for m in raw_metas
                ]
                skill_spans = [ProvenanceSpan(**sp) for sp in json.loads(res.skill_spans_json or "[]")]
                explanation = build_explanation(
                    doc_id=res.id,
                    clean_text=res.clean_text,
                    line_metas=line_metas,
                    skill_spans=skill_spans,
                    scored=scored,
                    model_ids_used=model_ids_used,
                    index_version=index_version,
                    trace_id=run.id,
                )
                scored_items.append(
                    {
                        "resume_id": res.id,
                        "display_name": f"Candidate {res.id}" if run.blind_mode else (res.name or res.id),
                        "years_experience": res.years_experience,
                        "overall_score": scored.overall_score,
                        "subscores": scored.subscores.model_dump(),
                        "must_have_gaps": scored.must_have_gaps,
                        "flags": {
                            "has_injection": res.has_injection,
                            "keyword_stuffed": res.keyword_stuffed,
                            "is_scanned": res.is_scanned,
                            "must_have_capped": scored.must_have_capped,
                        },
                        "explanation": explanation.model_dump(),
                    }
                )
            scored_items.sort(key=lambda x: (-x["overall_score"], x["resume_id"]))
            for idx, item in enumerate(scored_items, start=1):
                item["rank"] = idx

        _, tc2 = self.call_tool("decomposed_scorer", _score_and_explain)
        _, tc3 = self.call_tool("explanation_builder", lambda: len(scored_items))
        log_model_invocation(
            db,
            model_id="deterministic-rubric-scorer-v1",
            task="rubric_judge",
            latency_ms=round((time.perf_counter() - t_sc) * 1000.0, 2),
        )

        return {
            "scored_items": scored_items,
            "model_ids_used": model_ids_used,
            "scoring_config_version": scorer.version,
            "output": {
                "reranked_count": len(scored_items),
                "reranker_model": reranker.active_model_id,
                "top_score": scored_items[0]["overall_score"] if scored_items else 0.0,
            },
            "tool_calls": [tc1, tc2, tc3],
            "model_ids": model_ids_used,
            "tokens": 400,
        }


class CriticAgent(BaseAgent):
    name = "CriticAgent"
    allowed_tools = ("span_verifier", "stuffing_auditor")

    def execute(
        self,
        scored_items: list[dict[str, Any]],
        resumes_by_id: dict[str, Resume],
        iteration_count: int,
        max_iterations: int,
    ) -> dict[str, Any]:
        def _verify_all():
            verified = 0
            span_errors = []
            for item in scored_items:
                res = resumes_by_id[item["resume_id"]]
                exp = CandidateExplanation(**item["explanation"])
                ok, errs = verify_explanation_spans(exp, res.clean_text)
                if ok:
                    verified += 1
                else:
                    span_errors.extend(errs)
            return verified, span_errors

        (verified_count, span_errors), tc1 = self.call_tool("span_verifier", _verify_all)
        stuffed_flagged, tc2 = self.call_tool(
            "stuffing_auditor",
            lambda: [it["resume_id"] for it in scored_items if it["flags"]["keyword_stuffed"]],
        )

        needs_revise = len(scored_items) < 5 and len(resumes_by_id) >= 5 and iteration_count < max_iterations
        return {
            "needs_revise": needs_revise,
            "span_errors": span_errors,
            "output": {
                "spans_verified_candidates": verified_count,
                "span_error_count": len(span_errors),
                "stuffed_flagged": stuffed_flagged,
                "needs_revise": needs_revise,
            },
            "tool_calls": [tc1, tc2],
            "model_ids": [],
            "tokens": 150,
        }


class ComplianceAgent(BaseAgent):
    name = "ComplianceAgent"
    allowed_tools = ("pii_scrubber", "policy_guard")

    def execute(self, scored_items: list[dict[str, Any]], blind_mode: bool) -> dict[str, Any]:
        def _scrub():
            scrubbed = 0
            if blind_mode:
                for it in scored_items:
                    it["display_name"] = f"Candidate {it['resume_id']}"
                    scrubbed += 1
            return scrubbed

        def _policy():
            rec_reject_count = 0
            inj_flagged = []
            for it in scored_items:
                if it["flags"]["has_injection"]:
                    inj_flagged.append(it["resume_id"])
                # Recommend reject for candidates missing must-haves or stuffed/injected or low score,
                # NEVER directly set 'rejected' (requires human approval record!)
                if it["must_have_gaps"] or it["flags"]["keyword_stuffed"] or it["overall_score"] < 0.55:
                    it["decision_status"] = "recommended_reject"
                    rec_reject_count += 1
                else:
                    it["decision_status"] = "shortlisted"
            return rec_reject_count, inj_flagged

        scrubbed_count, tc1 = self.call_tool("pii_scrubber", _scrub)
        (rec_rejects, inj_flagged), tc2 = self.call_tool("policy_guard", _policy)

        return {
            "scored_items": scored_items,
            "output": {
                "blind_mode_scrubbed": scrubbed_count,
                "recommended_reject_count": rec_rejects,
                "injection_flagged": inj_flagged,
                "human_approval_required": True,
            },
            "tool_calls": [tc1, tc2],
            "model_ids": [],
            "tokens": 120,
        }


def _record_trace(
    db: Session,
    *,
    run_id: str,
    step_index: int,
    state: str,
    agent_name: str,
    input_obj: Any,
    output_summary: dict[str, Any],
    tool_calls: list[dict[str, Any]],
    model_ids: list[str],
    latency_ms: float,
    tokens: int,
    cost_usd: float = 0.0,
    error: str | None = None,
) -> None:
    inp_hash = hashlib.sha256(json.dumps(input_obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
    db.add(
        AgentTrace(
            id=f"tr_{uuid.uuid4().hex[:14]}",
            run_id=run_id,
            step_index=step_index,
            state=state,
            agent_name=agent_name,
            input_hash=inp_hash,
            output_summary_json=json.dumps(output_summary),
            tool_calls_json=json.dumps(tool_calls),
            model_ids_json=json.dumps(model_ids),
            latency_ms=latency_ms,
            tokens=tokens,
            cost_usd=cost_usd,
            error=error,
        )
    )
    db.flush()


class PipelineGraphState(TypedDict, total=False):
    run_id: str
    current_state: str
    pause_after_state: str | None
    halted: bool
    needs_revise: bool


def _build_ranking_graph(handlers: dict[str, Any]):
    """
    Construct the explicit 6-agent LangGraph StateGraph with cyclic CRITIQUED -> REVISE -> RETRIEVED edge,
    pause/resume entry routing, and MemorySaver checkpointing.
    """
    builder: StateGraph = StateGraph(PipelineGraphState)

    builder.add_node("route_entry", handlers["route_entry"])
    builder.add_node("planner_extractor", handlers["planner_extractor"])
    builder.add_node("retriever", handlers["retriever"])
    builder.add_node("ranker", handlers["ranker"])
    builder.add_node("critic", handlers["critic"])
    builder.add_node("revise_step", handlers["revise_step"])
    builder.add_node("compliance", handlers["compliance"])
    builder.add_node("persist_awaiting", handlers["persist_awaiting"])
    builder.add_node("complete_run", handlers["complete_run"])

    builder.add_edge(START, "route_entry")

    def _entry_edge(state: PipelineGraphState) -> str:
        if state.get("halted"):
            return END
        cur = state.get("current_state", "")
        if cur == "PLANNED":
            return "planner_extractor"
        if cur in ("JD_EXTRACTED", "REVISE"):
            return "retriever"
        if cur == "RETRIEVED":
            return "ranker"
        if cur == "RANKED":
            return "critic"
        if cur == "CRITIQUED":
            return "revise_step" if state.get("needs_revise") else "compliance"
        if cur == "COMPLIANCE_CHECKED":
            return "persist_awaiting"
        if cur == "AWAITING_HUMAN":
            return "complete_run"
        return END

    def _after(next_node: str):
        def _edge(state: PipelineGraphState) -> str:
            return END if state.get("halted") else next_node

        return _edge

    def _after_critic(state: PipelineGraphState) -> str:
        if state.get("halted"):
            return END
        return "revise_step" if state.get("needs_revise") else "compliance"

    builder.add_conditional_edges(
        "route_entry",
        _entry_edge,
        {
            "planner_extractor": "planner_extractor",
            "retriever": "retriever",
            "ranker": "ranker",
            "critic": "critic",
            "revise_step": "revise_step",
            "compliance": "compliance",
            "persist_awaiting": "persist_awaiting",
            "complete_run": "complete_run",
            END: END,
        },
    )
    builder.add_conditional_edges("planner_extractor", _after("retriever"), {"retriever": "retriever", END: END})
    builder.add_conditional_edges("retriever", _after("ranker"), {"ranker": "ranker", END: END})
    builder.add_conditional_edges("ranker", _after("critic"), {"critic": "critic", END: END})
    builder.add_conditional_edges(
        "critic",
        _after_critic,
        {"revise_step": "revise_step", "compliance": "compliance", END: END},
    )
    builder.add_conditional_edges("revise_step", _after("retriever"), {"retriever": "retriever", END: END})
    builder.add_conditional_edges(
        "compliance", _after("persist_awaiting"), {"persist_awaiting": "persist_awaiting", END: END}
    )
    builder.add_conditional_edges(
        "persist_awaiting", _after("complete_run"), {"complete_run": "complete_run", END: END}
    )
    builder.add_edge("complete_run", END)

    return builder.compile(checkpointer=MemorySaver())


def get_ranking_graph():
    """Return a structural compiled LangGraph StateGraph for inspection and verification."""
    noop = lambda state: state
    return _build_ranking_graph(
        {
            "route_entry": noop,
            "planner_extractor": noop,
            "retriever": noop,
            "ranker": noop,
            "critic": noop,
            "revise_step": noop,
            "compliance": noop,
            "persist_awaiting": noop,
            "complete_run": noop,
        }
    )


def execute_ranking_run(
    db: Session,
    run_id: str,
    *,
    pause_after_state: str | None = None,
) -> RankingRun:
    """
    Execute or resume a RankingRun through the explicit LangGraph 6-agent StateGraph.
    If interrupted mid-run (e.g. crash/pause), calling this again resumes from the saved checkpoint.
    """
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id)).scalar_one_or_none()
    if not run:
        raise ValueError(f"RankingRun '{run_id}' not found")
    if run.current_state in TERMINAL_STATES:
        return run

    job = db.execute(select(Job).where(Job.id == run.job_id)).scalar_one_or_none()
    if not job:
        transition_state(db, run, "FAILED")
        run.error_message = f"Job '{run.job_id}' not found"
        db.commit()
        return run

    resumes = db.execute(select(Resume).where(Resume.org_id == job.org_id)).scalars().all()
    resumes_by_id = {r.id: r for r in resumes}
    existing_traces = db.execute(select(AgentTrace).where(AgentTrace.run_id == run_id)).scalars().all()
    step_idx = len(existing_traces)
    run_start_t = time.perf_counter()

    cp = json.loads(run.checkpoint_json or "{}")

    planner = PlannerAgent()
    extractor = ExtractorAgent()
    retriever = RetrieverAgent()
    ranker = RankerAgent()
    critic = CriticAgent()
    compliance = ComplianceAgent()

    def _check_caps() -> bool:
        nonlocal step_idx
        elapsed = time.perf_counter() - run_start_t
        if elapsed > run.max_wall_time_s or run.tokens_used > run.max_tokens or run.iteration_count > run.max_iterations:
            run.error_message = (
                f"Cap exceeded (elapsed={elapsed:.2f}s/{run.max_wall_time_s}s, "
                f"tokens={run.tokens_used}/{run.max_tokens}, iter={run.iteration_count}/{run.max_iterations})"
            )
            transition_state(db, run, "FAILED_CAP_EXCEEDED")
            _record_trace(
                db,
                run_id=run.id,
                step_index=step_idx,
                state="FAILED_CAP_EXCEEDED",
                agent_name="StateMachineGuard",
                input_obj={"state": run.current_state},
                output_summary={"error": run.error_message, "framework": "langgraph-StateGraph"},
                tool_calls=[],
                model_ids=[],
                latency_ms=0.0,
                tokens=0,
                error=run.error_message,
            )
            step_idx += 1
            db.commit()
            return True
        return False

    def _should_halt() -> bool:
        return bool(pause_after_state and run.current_state == pause_after_state) or (
            run.current_state in TERMINAL_STATES
        )

    def node_route_entry(state: PipelineGraphState) -> PipelineGraphState:
        return {
            "run_id": run.id,
            "current_state": run.current_state,
            "pause_after_state": pause_after_state,
            "halted": run.current_state in TERMINAL_STATES,
            "needs_revise": bool(cp.get("needs_revise")),
        }

    def node_planner_extractor(state: PipelineGraphState) -> PipelineGraphState:
        nonlocal step_idx
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}

        t0 = time.perf_counter()
        res = planner.execute(job, run)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        run.tokens_used += res["tokens"]
        plan_out = dict(res["output"])
        plan_out["framework"] = "langgraph-StateGraph"
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="JD_EXTRACTED",
            agent_name=planner.name,
            input_obj={"job_id": job.id},
            output_summary=plan_out,
            tool_calls=res["tool_calls"],
            model_ids=res["model_ids"],
            latency_ms=lat,
            tokens=res["tokens"],
        )
        step_idx += 1

        t1 = time.perf_counter()
        ext_res = extractor.execute(db, job)
        lat2 = round((time.perf_counter() - t1) * 1000.0, 2)
        run.tokens_used += ext_res["tokens"]
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="JD_EXTRACTED",
            agent_name=extractor.name,
            input_obj={"job_id": job.id},
            output_summary=ext_res["output"],
            tool_calls=ext_res["tool_calls"],
            model_ids=ext_res["model_ids"],
            latency_ms=lat2,
            tokens=ext_res["tokens"],
        )
        step_idx += 1
        cp["jd_extracted"] = True
        transition_state(db, run, "JD_EXTRACTED", cp)
        db.commit()
        return {"current_state": run.current_state, "halted": _should_halt()}

    def node_retriever(state: PipelineGraphState) -> PipelineGraphState:
        nonlocal step_idx
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}

        t0 = time.perf_counter()
        top_n = 80 if run.iteration_count > 0 else 50
        ret_res = retriever.execute(db, job, run, resumes, top_n=top_n)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        run.tokens_used += ret_res["tokens"]
        run.index_version = ret_res["index_version"]
        fused_dicts = [
            {
                "doc_id": f.doc_id,
                "rrf_score": f.rrf_score,
                "bm25_rank": f.bm25_rank,
                "bm25_score": f.bm25_score,
                "dense_rank": f.dense_rank,
                "dense_score": f.dense_score,
            }
            for f in ret_res["fused"]
        ]
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="RETRIEVED",
            agent_name=retriever.name,
            input_obj={"job_id": job.id, "top_n": top_n},
            output_summary=ret_res["output"],
            tool_calls=ret_res["tool_calls"],
            model_ids=ret_res["model_ids"],
            latency_ms=lat,
            tokens=ret_res["tokens"],
        )
        step_idx += 1
        cp.update(
            {
                "fused": fused_dicts,
                "embedding_model_id": ret_res["embedding_model_id"],
                "index_version": ret_res["index_version"],
            }
        )
        transition_state(db, run, "RETRIEVED", cp)
        db.commit()
        return {"current_state": run.current_state, "halted": _should_halt()}

    def node_ranker(state: PipelineGraphState) -> PipelineGraphState:
        nonlocal step_idx
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}

        t0 = time.perf_counter()
        fused_objs = [FusedCandidate(**fd) for fd in cp.get("fused", [])]
        docs_by_id = {r.id: (r.masked_text if run.blind_mode else r.clean_text) for r in resumes}
        emb_id = cp.get("embedding_model_id", "tfidf-svd-256-local")
        idx_ver = cp.get("index_version", run.index_version)

        if not fused_objs:
            ret_res = retriever.execute(db, job, run, resumes, top_n=80)
            fused_objs = ret_res["fused"]
            emb_id = ret_res["embedding_model_id"]
            idx_ver = ret_res["index_version"]

        rk_res = ranker.execute(db, job, run, fused_objs, docs_by_id, resumes_by_id, emb_id, idx_ver)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        run.tokens_used += rk_res["tokens"]
        run.model_ids_used_json = json.dumps(rk_res["model_ids_used"])
        run.scoring_config_version = rk_res["scoring_config_version"]
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="RANKED",
            agent_name=ranker.name,
            input_obj={"candidate_count": len(fused_objs)},
            output_summary=rk_res["output"],
            tool_calls=rk_res["tool_calls"],
            model_ids=rk_res["model_ids"],
            latency_ms=lat,
            tokens=rk_res["tokens"],
        )
        step_idx += 1
        cp["scored_items"] = rk_res["scored_items"]
        transition_state(db, run, "RANKED", cp)
        db.commit()
        return {"current_state": run.current_state, "halted": _should_halt()}

    def node_critic(state: PipelineGraphState) -> PipelineGraphState:
        nonlocal step_idx
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}

        t0 = time.perf_counter()
        scored_items = cp.get("scored_items", [])
        cr_res = critic.execute(scored_items, resumes_by_id, run.iteration_count, run.max_iterations)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        run.tokens_used += cr_res["tokens"]
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="CRITIQUED",
            agent_name=critic.name,
            input_obj={"scored_count": len(scored_items)},
            output_summary=cr_res["output"],
            tool_calls=cr_res["tool_calls"],
            model_ids=cr_res["model_ids"],
            latency_ms=lat,
            tokens=cr_res["tokens"],
        )
        step_idx += 1
        needs_revise = bool(cr_res["needs_revise"])
        cp["needs_revise"] = needs_revise
        transition_state(db, run, "CRITIQUED", cp)
        db.commit()
        return {"current_state": run.current_state, "needs_revise": needs_revise, "halted": _should_halt()}

    def node_revise_step(state: PipelineGraphState) -> PipelineGraphState:
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}
        run.iteration_count += 1
        cp["fused"] = []
        cp["needs_revise"] = False
        transition_state(db, run, "REVISE", cp)
        db.commit()
        return {"current_state": run.current_state, "needs_revise": False, "halted": _should_halt()}

    def node_compliance(state: PipelineGraphState) -> PipelineGraphState:
        nonlocal step_idx
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}

        t0 = time.perf_counter()
        scored_items = cp.get("scored_items", [])
        co_res = compliance.execute(scored_items, run.blind_mode)
        lat = round((time.perf_counter() - t0) * 1000.0, 2)
        run.tokens_used += co_res["tokens"]
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="COMPLIANCE_CHECKED",
            agent_name=compliance.name,
            input_obj={"blind_mode": run.blind_mode, "count": len(scored_items)},
            output_summary=co_res["output"],
            tool_calls=co_res["tool_calls"],
            model_ids=co_res["model_ids"],
            latency_ms=lat,
            tokens=co_res["tokens"],
        )
        step_idx += 1
        cp["scored_items"] = co_res["scored_items"]
        transition_state(db, run, "COMPLIANCE_CHECKED", cp)
        db.commit()
        return {"current_state": run.current_state, "halted": _should_halt()}

    def node_persist_awaiting(state: PipelineGraphState) -> PipelineGraphState:
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}
        db.execute(delete(RankedCandidate).where(RankedCandidate.run_id == run.id))
        for item in cp.get("scored_items", []):
            db.add(
                RankedCandidate(
                    id=f"rc_{uuid.uuid4().hex[:14]}",
                    run_id=run.id,
                    job_id=job.id,
                    resume_id=item["resume_id"],
                    rank=item["rank"],
                    overall_score=item["overall_score"],
                    subscores_json=json.dumps(item["subscores"]),
                    must_have_gaps_json=json.dumps(item["must_have_gaps"]),
                    flags_json=json.dumps(item["flags"]),
                    decision_status=item["decision_status"],
                    explanation_json=json.dumps(item["explanation"]),
                )
            )
        transition_state(db, run, "AWAITING_HUMAN")
        db.commit()
        return {"current_state": run.current_state, "halted": _should_halt()}

    def node_complete_run(state: PipelineGraphState) -> PipelineGraphState:
        if _check_caps():
            return {"current_state": run.current_state, "halted": True}
        transition_state(db, run, "COMPLETED")
        db.commit()
        return {"current_state": run.current_state, "halted": True}

    graph = _build_ranking_graph(
        {
            "route_entry": node_route_entry,
            "planner_extractor": node_planner_extractor,
            "retriever": node_retriever,
            "ranker": node_ranker,
            "critic": node_critic,
            "revise_step": node_revise_step,
            "compliance": node_compliance,
            "persist_awaiting": node_persist_awaiting,
            "complete_run": node_complete_run,
        }
    )

    try:
        graph.invoke(
            {
                "run_id": run.id,
                "current_state": run.current_state,
                "pause_after_state": pause_after_state,
                "halted": False,
                "needs_revise": bool(cp.get("needs_revise")),
            },
            config={"configurable": {"thread_id": f"{run.id}:{uuid.uuid4().hex[:8]}"}, "recursion_limit": 25},
        )
        return run
    except Exception as exc:
        run.error_message = str(exc)
        if run.current_state not in TERMINAL_STATES:
            transition_state(db, run, "FAILED")
        _record_trace(
            db,
            run_id=run.id,
            step_index=step_idx,
            state="FAILED",
            agent_name="LangGraphRunner",
            input_obj={"state": run.current_state},
            output_summary={"error": str(exc)},
            tool_calls=[],
            model_ids=[],
            latency_ms=0.0,
            tokens=0,
            error=str(exc),
        )
        db.commit()
        raise
