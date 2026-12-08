from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.db.database import init_db
from backend.app.main import app
from backend.app.scripts.seed_db import seed_jds, seed_resumes_and_indexes, seed_users


@pytest.fixture(scope="module")
def pub_client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ats_pub")
    os.environ["ATS_DATABASE_URL"] = f"sqlite:///{(tmp / 'pub.db').as_posix()}"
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
        seed_resumes_and_indexes(db, get_settings().seed_data_dir, limit=18)
    finally:
        db.close()

    with TestClient(app) as client:
        yield client


def _tok(client: TestClient, username: str = "recruiter", password: str = "Recruiter@123") -> str:
    return client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()["access_token"]


def test_public_candidate_readability_ephemeral(pub_client):
    headers = {"Authorization": f"Bearer {_tok(pub_client)}"}
    before_total = pub_client.get("/api/v1/resumes", headers=headers).json()["total"]

    pdf_bytes = (get_settings().seed_data_dir / "resumes" / "R002.pdf").read_bytes()
    res = pub_client.post(
        "/api/v1/candidate-portal/readability",
        files={"file": ("my_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "ephemeral_public_check"
    assert body["stored"] is False
    assert 15 <= body["readability_score"] <= 100
    assert len(body["recommendations"]) >= 1
    assert len(body["best_fit_jobs"]) >= 1

    # Verify DB resume count unchanged (privacy-preserving ephemeral check)
    after_total = pub_client.get("/api/v1/resumes", headers=headers).json()["total"]
    assert after_total == before_total

    # Public jobs board works cleanly
    jobs_res = pub_client.get("/api/v1/candidate-portal/jobs")
    assert jobs_res.status_code == 200
    assert len(jobs_res.json()["jobs"]) >= 1


def test_feedback_mobility_transparency_and_job_clarity(pub_client):
    headers = {"Authorization": f"Bearer {_tok(pub_client)}"}

    # Extended JDAdvisorAgent / JobClarity checks
    adv = pub_client.post("/api/v1/jobs/J01/advise", headers=headers).json()
    assert "fairness_score" in adv
    assert "verified_fair_badge" in adv
    assert any(f["category"] == "Pay Transparency" for f in adv["findings"])

    # Run ranking
    rk = pub_client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=headers)
    assert rk.status_code == 202
    run_id = rk.json()["run_id"]
    cands = pub_client.get(f"/api/v1/rankings/{run_id}", headers=headers).json()["candidates"]
    target_rid = cands[-1]["resume_id"]

    # CandidateFeedbackAgent
    fb = pub_client.post(f"/api/v1/rankings/{run_id}/candidates/{target_rid}/feedback", headers=headers)
    assert fb.status_code == 200
    assert fb.json()["draft_feedback_email"]["requires_human_approval"] is True
    assert len(fb.json()["resume_improvements"]) >= 1

    # MobilityMatcherAgent
    mob = pub_client.post(f"/api/v1/rankings/{run_id}/candidates/{target_rid}/mobility", headers=headers)
    assert mob.status_code == 200
    assert "skill_bridges" in mob.json()
    assert len(mob.json()["alternative_roles"]) >= 1

    # TransparencyNoticeAgent
    trn = pub_client.post(f"/api/v1/rankings/{run_id}/candidates/{target_rid}/transparency-notice", headers=headers)
    assert trn.status_code == 200
    assert "ALGORITHMIC TRANSPARENCY" in trn.json()["notice_markdown"]
    assert f"/api/v1/resumes/{target_rid}" in trn.json()["erasure_endpoint"]


def test_fairness_audit_nl_search_and_whatif_simulator(pub_client):
    headers = {"Authorization": f"Bearer {_tok(pub_client)}"}

    # FairnessAuditAgent
    fair = pub_client.post("/api/v1/jobs/J01/fairness-audit", headers=headers)
    assert fair.status_code == 200
    fb = fair.json()
    assert -1.0 <= fb["spearman_rho"] <= 1.0
    assert 0.0 <= fb["top10_overlap"] <= 1.0
    assert fb["status"] in ("pass", "review_recommended")

    hist = pub_client.get("/api/v1/jobs/J01/fairness-audits", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["audits"]) >= 1

    # TalentSearchAgent (NL search)
    nl = pub_client.post(
        "/api/v1/resumes/search",
        json={"query": "Python engineer with 2+ years experience exclude stuffed", "limit": 10},
        headers=headers,
    )
    assert nl.status_code == 200
    nb = nl.json()
    assert "Python" in nb["parsed_filters"]["skills"]
    assert nb["parsed_filters"]["min_years"] == 2.0
    assert nb["parsed_filters"]["exclude_stuffed"] is True

    # What-If Simulator
    rk = pub_client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=headers)
    run_id = rk.json()["run_id"]
    sim = pub_client.post(
        f"/api/v1/rankings/{run_id}/simulate",
        json={"relaxed_must_have_groups": [["Python"]], "min_years_override": 1.0},
        headers=headers,
    )
    assert sim.status_code == 200
    assert len(sim.json()["candidates"]) >= 1


def test_pipeline_scorecard_outbox_and_human_qrels(pub_client):
    rec_h = {"Authorization": f"Bearer {_tok(pub_client, 'recruiter', 'Recruiter@123')}"}
    rk = pub_client.post("/api/v1/rankings?sync=true", json={"job_id": "J01"}, headers=rec_h)
    run_id = rk.json()["run_id"]
    cands = pub_client.get(f"/api/v1/rankings/{run_id}", headers=rec_h).json()["candidates"]
    rid = cands[0]["resume_id"]

    # Pipeline stage move to technical_interview succeeds
    mv = pub_client.post(
        "/api/v1/pipeline/move",
        json={"job_id": "J01", "resume_id": rid, "run_id": run_id, "stage": "technical_interview", "notes": "Strong Python span"},
        headers=rec_h,
    )
    assert mv.status_code == 200
    assert mv.json()["stage"] == "technical_interview"

    # Moving to rejected_approved without Approval record must be blocked (409)
    blocked = pub_client.post(
        "/api/v1/pipeline/move",
        json={"job_id": "J01", "resume_id": rid, "run_id": run_id, "stage": "rejected_approved"},
        headers=rec_h,
    )
    assert blocked.status_code == 409

    # Submit Interview Scorecard
    sc = pub_client.post(
        f"/api/v1/rankings/{run_id}/candidates/{rid}/scorecard",
        json={"overall_rating": 5, "recommendation": "strong_yes", "question_scores": [{"q": "Python", "score": 5}], "notes": "Clear architecture reasoning"},
        headers=rec_h,
    )
    assert sc.status_code == 201
    assert sc.json()["overall_rating"] == 5

    board = pub_client.get("/api/v1/pipeline?job_id=J01", headers=rec_h)
    assert board.status_code == 200
    assert any(it["resume_id"] == rid and it["scorecard_count"] >= 1 for it in board.json()["items"])

    # Outbox Queue & Dispatch
    queued = pub_client.post(
        "/api/v1/outbox/queue",
        json={"job_id": "J01", "resume_id": rid, "run_id": run_id, "subject": "Next steps", "body": "Hello!", "category": "outreach"},
        headers=rec_h,
    )
    assert queued.status_code == 201
    msg_id = queued.json()["id"]
    assert queued.json()["status"] == "queued_for_approval"

    disp = pub_client.post(f"/api/v1/outbox/{msg_id}/dispatch", headers=rec_h)
    assert disp.status_code == 200
    assert disp.json()["status"] == "dispatched"
    assert disp.json()["delivery_channel"] == "local_outbox_preview"

    # Human QREL feedback & live nDCG
    qrel = pub_client.post(
        "/api/v1/eval/qrels",
        json={"job_id": "J01", "resume_id": rid, "label": 3, "note": "Ideal match"},
        headers=rec_h,
    )
    assert qrel.status_code == 200
    assert qrel.json()["metrics"]["available"] is True
    assert qrel.json()["metrics"]["ndcg10_mean"] == 1.0


def test_public_portal_apply_status_and_retention_endpoints(pub_client):
    from backend.app.core.config import get_settings

    settings = get_settings()
    sample_pdf = sorted((settings.seed_data_dir / "resumes").glob("R004.*"))[0]

    # 1. Public candidate apply + observability headers
    with open(sample_pdf, "rb") as f:
        apply_res = pub_client.post(
            "/api/v1/candidate-portal/apply",
            data={"job_id": "J01", "full_name": "Zara Applicant", "email": "zara@example.com"},
            files={"file": (sample_pdf.name, f, "application/pdf")},
        )
    assert apply_res.status_code == 201
    assert "X-Request-ID" in apply_res.headers
    assert "X-Response-Time-Ms" in apply_res.headers
    applied_body = apply_res.json()
    assert applied_body["stage"] == "applied"
    rid = applied_body["resume_id"]

    # 2. Public application status lookup
    st_res = pub_client.get(f"/api/v1/candidate-portal/status/{rid}")
    assert st_res.status_code == 200
    assert st_res.json()["applications"][0]["job_id"] == "J01"
    assert st_res.json()["applications"][0]["stage"] == "applied"

    # 3. Retention report + dry-run purge endpoint (admin/approver/auditor)
    app_tok = _tok(pub_client, "approver", "Approver@123")
    rep = pub_client.get("/api/v1/privacy/retention-report", headers={"Authorization": f"Bearer {app_tok}"})
    assert rep.status_code == 200
    assert "policy_retention_days" in rep.json()

    dry = pub_client.post(
        "/api/v1/privacy/retention-purge?dry_run=true",
        headers={"Authorization": f"Bearer {app_tok}"},
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True

