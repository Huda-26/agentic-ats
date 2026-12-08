from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.core.config import get_settings
from backend.app.db.models import (
    AgentTrace,
    Approval,
    CandidatePipeline,
    EmailOutbox,
    HumanQrel,
    InterviewFeedback,
    RankedCandidate,
    RankingRun,
    Resume,
)
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex


def erase_candidate(
    db: Session,
    *,
    resume_id: str,
    actor: str,
    actor_role: str,
    reason: str = "GDPR/candidate erasure request",
) -> dict[str, Any]:
    """
    Erase candidate across ALL stores:
    1. Physical uploaded file (if under backend/storage/uploads)
    2. BM25 & Dense index entries
    3. RankedCandidate & Approval rows referencing resume_id
    4. Any PII / candidate reference inside RankingRun checkpoints & AgentTrace outputs
    5. Resume DB row
    6. Record a non-PII tombstone in the hash-chained AuditLog
    """
    resume = db.execute(select(Resume).where(Resume.id == resume_id)).scalar_one_or_none()
    if not resume:
        raise ValueError(f"Resume '{resume_id}' not found")

    candidate_name = resume.name
    candidate_email = resume.email
    candidate_phone = resume.phone
    file_path = Path(resume.file_path)

    # 1. Remove stored file only if inside managed uploads dir (never delete seed_data files!)
    settings = get_settings()
    removed_file = False
    try:
        resolved = file_path.resolve()
        uploads_resolved = settings.uploads_dir.resolve()
        if uploads_resolved in resolved.parents and resolved.exists():
            resolved.unlink()
            removed_file = True
    except Exception:
        pass

    # 2. Remove from saved BM25 and Dense indexes on disk
    bm25_removed = False
    bm25_path = settings.indexes_dir / "bm25.json"
    if bm25_path.exists():
        bm25 = BM25Index.load(bm25_path)
        if resume_id in bm25.doc_ids:
            kept = [(did, toks) for did, toks in zip(bm25.doc_ids, bm25.corpus_tokens) if did != resume_id]
            bm25.doc_ids = [d for d, _ in kept]
            bm25.corpus_tokens = [t for _, t in kept]
            from rank_bm25 import BM25Okapi
            bm25._bm25 = BM25Okapi(bm25.corpus_tokens) if bm25.corpus_tokens else None
            bm25.save(bm25_path)
            bm25_removed = True

    dense_removed = False
    dense_meta_path = settings.indexes_dir / "dense_meta.json"
    if dense_meta_path.exists():
        import numpy as np
        embedder = DenseEmbedder(cache_dir=settings.models_cache_dir, use_fallback=settings.use_fallback_models)
        dense = DenseIndex.load(settings.indexes_dir, embedder)
        if resume_id in dense.doc_ids:
            keep_mask = [i for i, did in enumerate(dense.doc_ids) if did != resume_id]
            dense.doc_ids = [dense.doc_ids[i] for i in keep_mask]
            dense.embeddings = dense.embeddings[keep_mask] if keep_mask else np.zeros((0, dense.embeddings.shape[1]), dtype=np.float32)
            dense._rebuild_faiss_index()
            dense.save(settings.indexes_dir)
            dense_removed = True

    # 3. Delete RankedCandidate, Approval, Pipeline, Scorecard, Qrel, and Outbox rows
    db.execute(delete(Approval).where(Approval.resume_id == resume_id))
    db.execute(delete(RankedCandidate).where(RankedCandidate.resume_id == resume_id))
    db.execute(delete(CandidatePipeline).where(CandidatePipeline.resume_id == resume_id))
    db.execute(delete(InterviewFeedback).where(InterviewFeedback.resume_id == resume_id))
    db.execute(delete(HumanQrel).where(HumanQrel.resume_id == resume_id))
    db.execute(delete(EmailOutbox).where(EmailOutbox.resume_id == resume_id))

    # 4. Scrub any PII/resume_id references from RankingRun checkpoints & AgentTrace outputs
    for run in db.execute(select(RankingRun)).scalars().all():
        if run.checkpoint_json and (resume_id in run.checkpoint_json or (candidate_name and candidate_name in run.checkpoint_json)):
            cp = json.loads(run.checkpoint_json)
            if "candidate_ids" in cp:
                cp["candidate_ids"] = [cid for cid in cp["candidate_ids"] if cid != resume_id]
            if "top_results" in cp:
                cp["top_results"] = [r for r in cp["top_results"] if r.get("resume_id") != resume_id]
            run.checkpoint_json = json.dumps(cp)

    for tr in db.execute(select(AgentTrace)).scalars().all():
        txt = tr.output_summary_json or ""
        changed = False
        for pii in (candidate_name, candidate_email, candidate_phone, resume_id):
            if pii and pii in txt:
                txt = txt.replace(pii, "[ERASED]")
                changed = True
        if changed:
            tr.output_summary_json = txt

    # 5. Delete Resume row
    db.execute(delete(Resume).where(Resume.id == resume_id))

    # 6. Non-PII tombstone in AuditLog
    audit_row = record_audit_event(
        db,
        actor=actor,
        actor_role=actor_role,
        action="candidate_erased",
        resource_type="resume",
        resource_id=resume_id,
        reason=reason,
        before_state={"resume_id": resume_id, "status": "present"},
        after_state={"resume_id": resume_id, "status": "erased_tombstone"},
    )
    db.commit()

    return {
        "erased_resume_id": resume_id,
        "file_removed": removed_file,
        "bm25_removed": bm25_removed,
        "dense_removed": dense_removed,
        "audit_tombstone_id": audit_row.id,
    }
