from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.audit.service import verify_audit_chain
from backend.app.compliance.approvals import guard_no_direct_adverse_status
from backend.app.core.config import get_settings
from backend.app.db.database import init_db
from backend.app.db.models import AgentTrace, Approval, AuditLog, RankedCandidate, RankingRun, Resume
from backend.app.main import app
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.scripts.seed_db import seed_jds, seed_users


@pytest.fixture()
def sec_client(tmp_path):
    os.environ["ATS_DATABASE_URL"] = f"sqlite:///{(tmp_path / 'sec.db').as_posix()}"
    os.environ["ATS_STORAGE_DIR"] = str(tmp_path / "storage")
    os.environ["ATS_UPLOADS_DIR"] = str(tmp_path / "uploads")
    os.environ["ATS_INDEXES_DIR"] = str(tmp_path / "indexes")
    os.environ["ATS_USE_FALLBACK_MODELS"] = "true"
    get_settings.cache_clear()

    from backend.app.db import database as db_mod
    db_mod.engine = db_mod._make_engine(os.environ["ATS_DATABASE_URL"])
    db_mod.SessionLocal = db_mod.sessionmaker(bind=db_mod.engine, autoflush=False, autocommit=False, future=True)
    init_db(db_mod.engine)

    db = db_mod.SessionLocal()
    try:
        seed_users(db)
        seed_jds(db, get_settings().seed_data_dir)
    finally:
        db.close()

    with TestClient(app) as client:
        yield client, db_mod


def test_erasure_removes_from_all_stores_and_audit_tamper_detection(sec_client):
    client, db_mod = sec_client
    tok = client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin@123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Upload a real seed PDF to managed uploads dir
    seed_pdf = get_settings().seed_data_dir / "resumes" / "R017.pdf"
    up = client.post(
        "/api/v1/resumes/upload",
        files=[("files", ("R017.pdf", seed_pdf.read_bytes(), "application/pdf"))],
        headers=headers,
    )
    assert up.status_code == 202
    rid = up.json()["resumes"][0]["id"]
    cand_name = up.json()["resumes"][0]["name"]

    # Run ranking so candidate exists in BM25, Dense, RankedCandidate, and AgentTrace
    rk = client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=headers)
    assert rk.status_code == 202
    run_id = rk.json()["run_id"]

    # Structural approval bypass check
    db = db_mod.SessionLocal()
    try:
        with pytest.raises(PermissionError):
            guard_no_direct_adverse_status(db, run_id, rid, "rejected")
    finally:
        db.close()

    # Propose reject so Approval row also exists
    client.post(
        "/api/v1/approvals",
        json={"run_id": run_id, "job_id": "J01", "resume_id": rid, "proposed_action": "reject", "reason": "test"},
        headers=headers,
    )

    # Erase candidate
    del_res = client.delete(f"/api/v1/resumes/{rid}?reason=GDPR+right+to+erasure", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["erased_resume_id"] == rid
    assert del_res.json()["file_removed"] is True

    # Prove absence in EVERY store
    settings = get_settings()
    assert not list(settings.uploads_dir.glob(f"{rid}*"))

    bm25 = BM25Index.load(settings.indexes_dir / "bm25.json")
    assert rid not in bm25.doc_ids

    dense = DenseIndex.load(settings.indexes_dir, DenseEmbedder(use_fallback=True))
    assert rid not in dense.doc_ids

    db = db_mod.SessionLocal()
    try:
        assert db.execute(select(Resume).where(Resume.id == rid)).scalar_one_or_none() is None
        assert db.execute(select(RankedCandidate).where(RankedCandidate.resume_id == rid)).scalars().all() == []
        assert db.execute(select(Approval).where(Approval.resume_id == rid)).scalars().all() == []
        for tr in db.execute(select(AgentTrace)).scalars().all():
            assert cand_name not in (tr.output_summary_json or "")
            assert rid not in (tr.output_summary_json or "")

        # Verify audit chain has tombstone and is valid
        ver = verify_audit_chain(db)
        assert ver["valid"] is True

        # Now tamper an audit row and prove verify_audit_chain detects it!
        row = db.execute(select(AuditLog).order_by(AuditLog.seq.asc()).limit(1)).scalar_one()
        row.reason = "TAMPERED BY ATTACKER"
        db.commit()

        tampered = verify_audit_chain(db)
        assert tampered["valid"] is False
        assert tampered["broken_at_seq"] == row.seq
    finally:
        db.close()
