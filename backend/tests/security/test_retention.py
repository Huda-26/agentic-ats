from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.app.compliance.retention import build_retention_report, execute_retention_purge
from backend.app.core.config import get_settings
from backend.app.db.database import _make_engine, init_db
from backend.app.db.models import CandidatePipeline, Job, Resume
from backend.app.ingest.service import ingest_resume_to_db
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex


def test_retention_dry_run_hired_protection_and_live_purge(tmp_path: Path):
    os.environ["ATS_DATABASE_URL"] = f"sqlite:///{(tmp_path / 'ret.db').as_posix()}"
    os.environ["ATS_STORAGE_DIR"] = str(tmp_path / "storage")
    os.environ["ATS_UPLOADS_DIR"] = str(tmp_path / "uploads")
    os.environ["ATS_INDEXES_DIR"] = str(tmp_path / "indexes")
    os.environ["ATS_USE_FALLBACK_MODELS"] = "true"
    get_settings.cache_clear()

    from backend.app.db import database as db_mod

    db_mod.engine = _make_engine(os.environ["ATS_DATABASE_URL"])
    db_mod.SessionLocal = db_mod.sessionmaker(bind=db_mod.engine, autoflush=False, autocommit=False, future=True)
    init_db(db_mod.engine)

    settings = get_settings()
    seed_resumes = settings.seed_data_dir / "resumes"
    src_old = sorted(seed_resumes.glob("R001.*"))[0]
    src_hired = sorted(seed_resumes.glob("R002.*"))[0]

    db = db_mod.SessionLocal()
    try:
        db.add(Job(id="J_RET", title="Retention Test Role", raw_text="Python FastAPI", org_id="default-org"))
        r_old, _ = ingest_resume_to_db(db, file_path=src_old, doc_id="R_EXPIRED", org_id="default-org")
        r_hired, _ = ingest_resume_to_db(db, file_path=src_hired, doc_id="R_HIRED", org_id="default-org")

        # Age both resumes past 400 days
        old_ts = datetime.now(timezone.utc) - timedelta(days=400)
        r_old.created_at = old_ts
        r_hired.created_at = old_ts
        db.add(
            CandidatePipeline(
                id="pipe_hired_1",
                job_id="J_RET",
                resume_id="R_HIRED",
                stage="hired",
                org_id="default-org",
            )
        )
        db.commit()

        docs = [("R_EXPIRED", r_old.clean_text), ("R_HIRED", r_hired.clean_text)]
        bm25 = BM25Index()
        bm25.build(docs)
        bm25.save(settings.indexes_dir / "bm25.json")
        dense = DenseIndex(embedder=DenseEmbedder(use_fallback=True))
        dense.build(docs)
        dense.save(settings.indexes_dir)

        report = build_retention_report(db, org_id="default-org", retention_days=365)
        assert report["expired_eligible_count"] == 1
        assert report["protected_hired_count"] == 1
        assert report["expired_candidates"][0]["resume_id"] == "R_EXPIRED"

        dry = execute_retention_purge(
            db, org_id="default-org", actor="admin", actor_role="admin", retention_days=365, dry_run=True
        )
        assert dry["dry_run"] is True
        assert dry["purged_count"] == 0
        assert db.get(Resume, "R_EXPIRED") is not None

        live = execute_retention_purge(
            db, org_id="default-org", actor="admin", actor_role="admin", retention_days=365, dry_run=False
        )
        assert live["dry_run"] is False
        assert live["purged_ids"] == ["R_EXPIRED"]
        assert db.get(Resume, "R_EXPIRED") is None
        assert db.get(Resume, "R_HIRED") is not None

        bm25_after = BM25Index.load(settings.indexes_dir / "bm25.json")
        dense_after = DenseIndex.load(settings.indexes_dir, DenseEmbedder(use_fallback=True))
        assert "R_EXPIRED" not in bm25_after.doc_ids
        assert "R_EXPIRED" not in dense_after.doc_ids
    finally:
        db.close()
