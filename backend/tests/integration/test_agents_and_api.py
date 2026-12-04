from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.agents.state_machine import (
    IllegalStateTransitionError,
    PlannerAgent,
    ToolPermissionError,
    execute_ranking_run,
    transition_state,
)
from backend.app.core.config import get_settings
from backend.app.db.database import SessionLocal, init_db
from backend.app.db.models import RankingRun
from backend.app.main import app
from backend.app.scripts.seed_db import seed_jds, seed_resumes_and_indexes, seed_users


@pytest.fixture(scope="module")
def seeded_client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ats_int")
    os.environ["ATS_DATABASE_URL"] = f"sqlite:///{(tmp / 'test.db').as_posix()}"
    os.environ["ATS_STORAGE_DIR"] = str(tmp / "storage")
    os.environ["ATS_UPLOADS_DIR"] = str(tmp / "uploads")
    os.environ["ATS_INDEXES_DIR"] = str(tmp / "indexes")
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
        seed_resumes_and_indexes(db, get_settings().seed_data_dir, limit=18)
    finally:
        db.close()

    with TestClient(app) as client:
        yield client


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_illegal_state_transition_and_tool_whitelist(seeded_client):
    from backend.app.db.database import SessionLocal
    db = SessionLocal()
    try:
        run = RankingRun(id="run_illegal_test", job_id="J01", status="PLANNED", current_state="PLANNED")
        with pytest.raises(IllegalStateTransitionError):
            transition_state(db, run, "COMPLETED")
        agent = PlannerAgent()
        with pytest.raises(ToolPermissionError):
            agent.call_tool("bm25_search", lambda: None)
    finally:
        db.rollback()
        db.close()


def test_checkpoint_pause_and_resume_and_cap_exceeded(seeded_client):
    from backend.app.db.database import SessionLocal
    db = SessionLocal()
    try:
        run = RankingRun(id="run_resume_test", job_id="J01", status="PLANNED", current_state="PLANNED")
        db.add(run)
        db.commit()

        # Pause mid-run at RANKED
        paused = execute_ranking_run(db, "run_resume_test", pause_after_state="RANKED")
        assert paused.current_state == "RANKED"

        # Resume from checkpoint
        resumed = execute_ranking_run(db, "run_resume_test")
        assert resumed.current_state == "COMPLETED"

        # Cap-exceeded test
        cap_run = RankingRun(
            id="run_cap_test", job_id="J01", status="PLANNED", current_state="PLANNED", max_tokens=50
        )
        db.add(cap_run)
        db.commit()
        failed_cap = execute_ranking_run(db, "run_cap_test")
        assert failed_cap.current_state == "FAILED_CAP_EXCEEDED"
    finally:
        db.close()


def test_full_api_ranking_trace_models_and_approvals(seeded_client):
    rec_tok = _login(seeded_client, "recruiter", "Recruiter@123")
    app_tok = _login(seeded_client, "approver", "Approver@123")

    # 1. Start ranking with idempotency key (sync=true)
    r1 = seeded_client.post(
        "/api/v1/rankings?sync=true",
        json={"job_id": "J01", "blind_mode": False},
        headers={"Authorization": f"Bearer {rec_tok}", "Idempotency-Key": "idem-1"},
    )
    assert r1.status_code == 202
    run_id = r1.json()["run_id"]

    # Idempotent replay returns same run_id
    r2 = seeded_client.post(
        "/api/v1/rankings?sync=true",
        json={"job_id": "J01", "blind_mode": False},
        headers={"Authorization": f"Bearer {rec_tok}", "Idempotency-Key": "idem-1"},
    )
    assert r2.json()["run_id"] == run_id

    # 2. Fetch ranking results and verify explanation & fallback model ids
    detail = seeded_client.get(f"/api/v1/rankings/{run_id}", headers={"Authorization": f"Bearer {rec_tok}"})
    assert detail.status_code == 200
    body = detail.json()
    assert body["run"]["status"] == "COMPLETED"
    assert len(body["candidates"]) > 0
    assert "tfidf-svd-256-local" in body["run"]["model_ids_used"]
    assert "deterministic-feature-reranker-v1" in body["run"]["model_ids_used"]

    # 3. Trace viewer API
    trace = seeded_client.get(f"/api/v1/runs/{run_id}/trace", headers={"Authorization": f"Bearer {rec_tok}"})
    assert trace.status_code == 200
    steps = trace.json()["steps"]
    agents_seen = {s["agent_name"] for s in steps}
    assert {"PlannerAgent", "ExtractorAgent", "RetrieverAgent", "RankerAgent", "CriticAgent", "ComplianceAgent"} <= agents_seen

    # 4. Models + model cards
    models = seeded_client.get("/api/v1/models", headers={"Authorization": f"Bearer {rec_tok}"})
    assert models.status_code == 200
    assert len(models.json()["models"]) >= 4
    card = seeded_client.get("/api/v1/models/tfidf-svd-256-local/card", headers={"Authorization": f"Bearer {rec_tok}"})
    assert card.status_code == 200
    assert "licence" in card.json()

    # 5. Human approval workflow (recruiter proposes reject; recruiter cannot decide; approver decides)
    cand = body["candidates"][-1]
    prop = seeded_client.post(
        "/api/v1/approvals",
        json={
            "run_id": run_id,
            "job_id": "J01",
            "resume_id": cand["resume_id"],
            "proposed_action": "reject",
            "reason": "Missing Python & FastAPI must-haves",
        },
        headers={"Authorization": f"Bearer {rec_tok}"},
    )
    assert prop.status_code == 201
    apr_id = prop.json()["id"]

    forbid = seeded_client.post(
        f"/api/v1/approvals/{apr_id}/decide",
        json={"decision": "approved", "reason": "Unauthorized attempt"},
        headers={"Authorization": f"Bearer {rec_tok}"},
    )
    assert forbid.status_code == 403

    ok_dec = seeded_client.post(
        f"/api/v1/approvals/{apr_id}/decide",
        json={"decision": "approved", "reason": "Confirmed missing must-have criteria"},
        headers={"Authorization": f"Bearer {app_tok}"},
    )
    assert ok_dec.status_code == 200
    assert ok_dec.json()["status"] == "approved"

    # 6. Audit chain valid
    aud = seeded_client.get("/api/v1/audit/verify", headers={"Authorization": f"Bearer {app_tok}"})
    assert aud.status_code == 200
    assert aud.json()["valid"] is True
