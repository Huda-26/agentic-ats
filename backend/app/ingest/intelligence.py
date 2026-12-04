from __future__ import annotations

import json
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings, load_scoring_config
from backend.app.db.models import Job, Resume
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.scoring.scorer import DecomposedScorer


def analyze_resume_intelligence(db: Session, *, resume_id: str, org_id: str) -> dict[str, Any]:
    target = db.execute(select(Resume).where(Resume.id == resume_id, Resume.org_id == org_id)).scalar_one_or_none()
    if not target:
        raise ValueError(f"Resume '{resume_id}' not found")

    others = db.execute(select(Resume).where(Resume.org_id == org_id, Resume.id != resume_id)).scalars().all()

    # 1. Duplicate / Re-applicant Detection (email/phone match + dense similarity)
    duplicates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for r in others:
        reasons = []
        if target.email and r.email and target.email.strip().lower() == r.email.strip().lower():
            reasons.append("matching_email")
        if target.phone and r.phone and target.phone.strip() == r.phone.strip():
            reasons.append("matching_phone")
        if reasons:
            seen_ids.add(r.id)
            duplicates.append(
                {
                    "resume_id": r.id,
                    "filename": r.filename,
                    "name": r.name or r.id,
                    "reasons": reasons,
                    "similarity": 1.0,
                }
            )

    # Check dense embedding similarity if index exists
    settings = get_settings()
    dense_meta = settings.indexes_dir / "dense_meta.json"
    if dense_meta.exists():
        cfg = load_scoring_config()["retrieval"]
        embedder = DenseEmbedder(
            model_id=cfg["embedding_model"],
            fallback_model_id=cfg["fallback_embedding_model"],
            cache_dir=settings.models_cache_dir,
            use_fallback=settings.use_fallback_models,
        )
        dense = DenseIndex.load(settings.indexes_dir, embedder)
        if resume_id in dense.doc_ids and len(dense.doc_ids) > 1:
            t_idx = dense.doc_ids.index(resume_id)
            t_vec = dense.embeddings[t_idx]
            sims = dense.embeddings @ t_vec
            others_map = {r.id: r for r in others}
            for did, sim in zip(dense.doc_ids, sims):
                if did == resume_id or did in seen_ids:
                    continue
                if float(sim) >= 0.92 and did in others_map:
                    r = others_map[did]
                    seen_ids.add(did)
                    duplicates.append(
                        {
                            "resume_id": r.id,
                            "filename": r.filename,
                            "name": r.name or r.id,
                            "reasons": ["high_semantic_similarity"],
                            "similarity": round(float(sim), 3),
                        }
                    )

    duplicates.sort(key=lambda d: -d["similarity"])

    # 2. Reverse Job Match (top-3 matching open jobs)
    jobs = db.execute(select(Job).where(Job.org_id == org_id)).scalars().all()
    scorer = DecomposedScorer()
    listed = json.loads(target.skills_listed_json or "[]")
    evidenced = json.loads(target.skills_evidenced_json or "[]")

    job_matches: list[dict[str, Any]] = []
    for j in jobs:
        jd_dict = {
            "title": j.title,
            "min_years": j.min_years,
            "must_have_groups": json.loads(j.must_have_groups_json or "[]"),
            "nice_to_have": json.loads(j.nice_to_have_json or "[]"),
            "text": j.raw_text,
        }
        sc = scorer.score_candidate(
            jd=jd_dict,
            skills_listed=listed,
            skills_evidenced=evidenced,
            years_experience=target.years_experience,
            semantic_relevance=0.65,  # baseline proxy prior to full rerank
            keyword_stuffed=target.keyword_stuffed,
            stuffing_score=target.stuffing_score,
            has_injection=target.has_injection,
        )
        job_matches.append(
            {
                "job_id": j.id,
                "title": j.title,
                "company": j.company,
                "fit_score": sc.overall_score,
                "must_have_coverage": sc.subscores.must_have_coverage,
                "must_have_gaps": sc.must_have_gaps,
            }
        )

    job_matches.sort(key=lambda x: (-x["fit_score"], -x["must_have_coverage"], x["job_id"]))
    return {
        "resume_id": resume_id,
        "potential_duplicates": duplicates[:5],
        "best_fit_jobs": job_matches[:3],
    }
