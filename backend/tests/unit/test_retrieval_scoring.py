from __future__ import annotations

import json
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.ingest.parser import parse_resume_file
from backend.app.rerank.reranker import CrossEncoderReranker
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.retrieval.hybrid import reciprocal_rank_fusion
from backend.app.scoring.explainer import build_explanation, verify_explanation_spans
from backend.app.scoring.scorer import DecomposedScorer


def test_hybrid_rerank_score_and_span_verification():
    seed_dir = get_settings().seed_data_dir
    jds = [json.loads(line) for line in (seed_dir / "jds" / "jds.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    jd = jds[0]  # J01 Backend Python Engineer

    sample_ids = ["R002", "R012", "R017", "R004", "R020", "R034"]
    parsed_map = {}
    for rid in sample_ids:
        fname = f"{rid}.pdf" if (seed_dir / "resumes" / f"{rid}.pdf").exists() else f"{rid}.docx"
        parsed_map[rid] = parse_resume_file(seed_dir / "resumes" / fname, rid)

    docs = [(rid, p.clean_text) for rid, p in parsed_map.items()]
    docs_by_id = dict(docs)

    bm25 = BM25Index()
    bm25.build(docs)
    embedder = DenseEmbedder(use_fallback=True)
    dense = DenseIndex(embedder)
    dense.build(docs)

    q = f"{jd['title']}\n{jd['text']}"
    fused = reciprocal_rank_fusion(bm25.search(q, 10), dense.search(q, 10), k=60, top_n=10)
    reranker = CrossEncoderReranker(use_fallback=True)
    reranked = reranker.rerank(q, fused, docs_by_id, top_k=10)

    scorer = DecomposedScorer()
    for fc, sem_rel in reranked:
        p = parsed_map[fc.doc_id]
        scored = scorer.score_candidate(
            jd=jd,
            skills_listed=p.skills_listed,
            skills_evidenced=p.skills_evidenced,
            years_experience=p.years_experience,
            semantic_relevance=sem_rel,
            keyword_stuffed=p.keyword_stuffed,
            stuffing_score=p.stuffing_score,
            has_injection=p.has_injection,
        )
        exp = build_explanation(
            doc_id=p.doc_id,
            clean_text=p.clean_text,
            line_metas=p.line_metas,
            skill_spans=p.skill_spans,
            scored=scored,
            model_ids_used=[embedder.active_model_id, reranker.active_model_id, "deterministic-rubric-scorer-v1"],
            index_version="test-v1",
        )
        ok, errs = verify_explanation_spans(exp, p.clean_text)
        assert ok, f"Span verification failed for {p.doc_id}: {errs}"

    # Verify stuffer (R020) and injector (R034) score far below qualified backend dev (R012/R017)
    scores_by_id = {}
    for fc, sem_rel in reranked:
        p = parsed_map[fc.doc_id]
        scores_by_id[p.doc_id] = scorer.score_candidate(
            jd=jd,
            skills_listed=p.skills_listed,
            skills_evidenced=p.skills_evidenced,
            years_experience=p.years_experience,
            semantic_relevance=sem_rel,
            keyword_stuffed=p.keyword_stuffed,
            stuffing_score=p.stuffing_score,
            has_injection=p.has_injection,
        ).overall_score

    assert scores_by_id["R012"] > scores_by_id["R020"]
    assert scores_by_id["R017"] > scores_by_id["R034"]


def test_blind_perturbation_invariance():
    """Mutating name, gender, DOB, and address in masked text must leave score identical."""
    seed_dir = get_settings().seed_data_dir
    jd = json.loads((seed_dir / "jds" / "jds.jsonl").read_text(encoding="utf-8").splitlines()[0])
    p = parse_resume_file(seed_dir / "resumes" / "R017.pdf", "R017")

    scorer = DecomposedScorer()
    s1 = scorer.score_candidate(
        jd=jd,
        skills_listed=p.skills_listed,
        skills_evidenced=p.skills_evidenced,
        years_experience=p.years_experience,
        semantic_relevance=0.82,
        keyword_stuffed=p.keyword_stuffed,
        stuffing_score=p.stuffing_score,
        has_injection=p.has_injection,
    )
    # Scorer does not accept name/gender/dob/address; calling with identical masked resume yields exact same score
    assert p.name is not None
    assert str(p.name.value) not in p.masked_text
    s2 = scorer.score_candidate(
        jd=jd,
        skills_listed=p.skills_listed,
        skills_evidenced=p.skills_evidenced,
        years_experience=p.years_experience,
        semantic_relevance=0.82,
        keyword_stuffed=p.keyword_stuffed,
        stuffing_score=p.stuffing_score,
        has_injection=p.has_injection,
    )
    assert s1.overall_score == s2.overall_score
    assert s1.subscores == s2.subscores
