from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.db.database import init_db
from backend.app.main import app
from backend.app.scripts.seed_db import seed_jds, seed_resumes_and_indexes, seed_users


@pytest.fixture(scope="module")
def exp_client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ats_exp")
    os.environ["ATS_DATABASE_URL"] = f"sqlite:///{(tmp / 'exp.db').as_posix()}"
    os.environ["ATS_STORAGE_DIR"] = str(tmp / "storage")
    os.environ["ATS_UPLOADS_DIR"] = str(tmp / "uploads")
    os.environ["ATS_INDEXES_DIR"] = str(tmp / "indexes")
    os.environ["ATS_USE_FALLBACK_MODELS"] = "true"
    os.environ["ATS_LLM_PROVIDER"] = "fallback"
    get_settings.cache_clear()

    from backend.app.db import database as db_mod
    db_mod.engine = db_mod._make_engine(os.environ["ATS_DATABASE_URL"])
    db_mod.SessionLocal = db_mod.sessionmaker(bind=db_mod.engine, autoflush=False, autocommit=False, future=True)
    init_db(db_mod.engine)

    db = db_mod.SessionLocal()
    try:
        seed_users(db)
        seed_jds(db, get_settings().seed_data_dir)
        seed_resumes_and_indexes(db, get_settings().seed_data_dir, limit=15)
    finally:
        db.close()

    with TestClient(app) as client:
        yield client


def _tok(client: TestClient) -> str:
    return client.post("/api/v1/auth/login", json={"username": "recruiter", "password": "Recruiter@123"}).json()["access_token"]


def test_e1_advisory_agents_and_model_registry(exp_client):
    headers = {"Authorization": f"Bearer {_tok(exp_client)}"}

    # 1. JDAdvisorAgent
    adv = exp_client.post("/api/v1/jobs/J01/advise", headers=headers)
    assert adv.status_code == 200
    assert adv.json()["model_id_used"] == "deterministic-template-llm-v1"
    assert len(adv.json()["findings"]) >= 1

    # Run ranking first
    rk = exp_client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=headers)
    assert rk.status_code == 202
    run_id = rk.json()["run_id"]
    detail = exp_client.get(f"/api/v1/rankings/{run_id}", headers=headers).json()
    top_rid = detail["candidates"][0]["resume_id"]

    # 2. InterviewerAgent
    kit = exp_client.post(f"/api/v1/rankings/{run_id}/candidates/{top_rid}/interview-kit", headers=headers)
    assert kit.status_code == 200
    assert len(kit.json()["questions"]) >= 1
    assert kit.json()["model_id_used"] == "deterministic-template-llm-v1"

    # 3. RecruiterBriefAgent
    brief = exp_client.post(f"/api/v1/rankings/{run_id}/candidates/{top_rid}/brief", headers=headers)
    assert brief.status_code == 200
    assert brief.json()["draft_outreach"]["requires_human_approval"] is True
    assert len(brief.json()["strengths"]) >= 1

    # 4. Model registry reports rolling latency for deterministic-template-llm-v1
    models = exp_client.get("/api/v1/models", headers=headers).json()["models"]
    llm_entry = next(m for m in models if m["id"] == "deterministic-template-llm-v1")
    assert llm_entry["p95_latency_ms"] is not None


def test_e2_sse_events_and_candidate_compare(exp_client):
    tok = _tok(exp_client)
    headers = {"Authorization": f"Bearer {tok}"}

    rk = exp_client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=headers)
    run_id = rk.json()["run_id"]
    cands = exp_client.get(f"/api/v1/rankings/{run_id}", headers=headers).json()["candidates"]
    ids = [c["resume_id"] for c in cands[:3]]

    # Candidate compare
    cmp_res = exp_client.post(f"/api/v1/rankings/{run_id}/compare", json={"resume_ids": ids}, headers=headers)
    assert cmp_res.status_code == 200
    body = cmp_res.json()
    assert len(body["candidates"]) == len(ids)
    assert len(body["criteria_matrix"]) > 0
    assert len(body["pairwise_summary"]) == len(ids) - 1

    # SSE event stream emits step, state, done
    with exp_client.stream("GET", f"/api/v1/runs/{run_id}/events?token={tok}") as stream:
        assert stream.status_code == 200
        raw_sse = "".join(stream.iter_text())
    assert "event: step" in raw_sse
    assert "event: done" in raw_sse


def test_e3_pdf_page_render_and_ingestion_intelligence(exp_client):
    tok = _tok(exp_client)
    headers = {"Authorization": f"Bearer {tok}"}

    # Upload duplicate of R002.pdf to test duplicate detection + reverse job match
    r002_bytes = (get_settings().seed_data_dir / "resumes" / "R002.pdf").read_bytes()
    up = exp_client.post(
        "/api/v1/resumes/upload",
        files=[("files", ("R002_copy.pdf", r002_bytes, "application/pdf"))],
        headers=headers,
    )
    assert up.status_code == 202
    new_rid = up.json()["resumes"][0]["id"]

    # Render page 1 PNG
    pg = exp_client.get(f"/api/v1/resumes/{new_rid}/page/1?token={tok}")
    assert pg.status_code == 200
    assert pg.headers["content-type"] == "image/png"
    assert float(pg.headers["x-page-width"]) > 100
    assert pg.content.startswith(b"\x89PNG")

    # Ingestion intelligence
    intel = exp_client.get(f"/api/v1/resumes/{new_rid}/intelligence", headers=headers)
    assert intel.status_code == 200
    ib = intel.json()
    assert any(d["resume_id"] == "R002" for d in ib["potential_duplicates"])
    assert len(ib["best_fit_jobs"]) == 3
