from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

import fitz
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.agents.advisory_agents import InterviewerAgent, JDAdvisorAgent, RecruiterBriefAgent
from backend.app.agents.public_agents import (
    CandidateFeedbackAgent,
    MobilityMatcherAgent,
    ResumeReadabilityAgent,
    TransparencyNoticeAgent,
)
from backend.app.agents.state_machine import TERMINAL_STATES, execute_ranking_run
from backend.app.agents.workflow_agents import (
    FairnessAuditAgent,
    TalentSearchAgent,
    compute_human_qrel_metrics,
    simulate_what_if_ranking,
)
from backend.app.audit.service import record_audit_event, verify_audit_chain
from backend.app.comms.service import dispatch_outbox_email, emit_webhook_event, queue_outbox_email, serialize_outbox
from backend.app.compliance.approvals import decide_approval, guard_no_direct_adverse_status, propose_adverse_action
from backend.app.compliance.erasure import erase_candidate
from backend.app.compliance.retention import build_retention_report, execute_retention_purge
from backend.app.core.config import get_settings, load_scoring_config
from backend.app.core.security import (
    create_token,
    decode_token,
    get_current_user,
    require_roles,
    verify_password,
)
from backend.app.db import database as db_mod
from backend.app.db.database import get_database_backend_info, get_db
from backend.app.retrieval.dense_index import DenseIndex
from backend.app.db.models import (
    AgentTrace,
    Approval,
    AuditLog,
    CandidatePipeline,
    EmailOutbox,
    FairnessAuditRecord,
    HumanQrel,
    InterviewFeedback,
    Job,
    RankedCandidate,
    RankingRun,
    Resume,
    User,
)
from backend.app.ingest.intelligence import analyze_resume_intelligence
from backend.app.ingest.service import ingest_resume_to_db
from backend.app.registry.service import get_model_card, list_models


router = APIRouter()

# Simple sliding-window in-memory rate limiter
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def rate_limit(limit: int = 60, window_s: int = 60):
    def _dep(request: Request) -> None:
        key = f"{request.client.host if request.client else 'local'}:{request.url.path}"
        now = time.time()
        bucket = [t for t in _RATE_BUCKETS[key] if now - t < window_s]
        if len(bucket) >= limit:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please slow down.")
        bucket.append(now)
        _RATE_BUCKETS[key] = bucket

    return _dep


# --- Auth ---
class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


def _runtime_stack_info() -> dict[str, Any]:
    db_info = get_database_backend_info(db_mod.engine)
    return {
        "frontend": "React.js (React 18 + Next.js 15)",
        "backend": "Python + FastAPI",
        "database": "PostgreSQL (SQLAlchemy + psycopg + Alembic)" if db_info["is_postgres"] else "SQLite fallback (PostgreSQL + psycopg + Alembic ready via DATABASE_URL)",
        "database_details": db_info,
        "vector_search": f"FAISS ({DenseIndex.vector_engine})",
        "agent_framework": "LangGraph (StateGraph + MemorySaver)",
        "ai_models": "Hugging Face (BAAI/bge-small-en-v1.5 + cross-encoder/ms-marco-MiniLM-L-6-v2)",
    }


@router.get("/health")
def health():
    return {"status": "ok", "service": "agentic-ats", "stack": _runtime_stack_info()}


@router.post("/auth/login", dependencies=[Depends(rate_limit(limit=30, window_s=60))])
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    access = create_token(user, "access")
    refresh = create_token(user, "refresh")
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "org_id": user.org_id,
        },
    }


@router.post("/auth/refresh")
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Refresh token required")
    user = db.execute(select(User).where(User.username == payload.get("sub"))).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    return {"access_token": create_token(user, "access"), "token_type": "bearer"}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "org_id": user.org_id,
    }


# --- Dashboard summary ---
@router.get("/dashboard/summary")
def dashboard_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_resumes = db.execute(select(func.count(Resume.id)).where(Resume.org_id == user.org_id)).scalar_one()
    scanned_count = db.execute(
        select(func.count(Resume.id)).where(Resume.org_id == user.org_id, Resume.is_scanned == True)
    ).scalar_one()
    injection_count = db.execute(
        select(func.count(Resume.id)).where(Resume.org_id == user.org_id, Resume.has_injection == True)
    ).scalar_one()
    stuffed_count = db.execute(
        select(func.count(Resume.id)).where(Resume.org_id == user.org_id, Resume.keyword_stuffed == True)
    ).scalar_one()

    total_jobs = db.execute(select(func.count(Job.id)).where(Job.org_id == user.org_id)).scalar_one()
    pending_approvals = db.execute(
        select(func.count(Approval.id)).where(Approval.org_id == user.org_id, Approval.status == "pending_approval")
    ).scalar_one()
    approved_count = db.execute(
        select(func.count(Approval.id)).where(Approval.org_id == user.org_id, Approval.status == "approved")
    ).scalar_one()
    overridden_count = db.execute(
        select(func.count(Approval.id)).where(Approval.org_id == user.org_id, Approval.status == "overridden")
    ).scalar_one()

    shortlisted_count = db.execute(
        select(func.count(RankedCandidate.id)).where(RankedCandidate.decision_status == "shortlisted")
    ).scalar_one()
    rec_reject_count = db.execute(
        select(func.count(RankedCandidate.id)).where(RankedCandidate.decision_status == "recommended_reject")
    ).scalar_one()

    recent_runs = db.execute(
        select(RankingRun).where(RankingRun.org_id == user.org_id).order_by(RankingRun.created_at.desc()).limit(6)
    ).scalars().all()
    jobs_list = db.execute(select(Job).where(Job.org_id == user.org_id).order_by(Job.id.asc())).scalars().all()
    models = [m.model_dump() for m in list_models(db)]

    return {
        "pipeline_tiles": {
            "total_resumes": total_resumes,
            "shortlisted": shortlisted_count,
            "recommended_reject": rec_reject_count,
            "pending_approvals": pending_approvals,
            "decided_approvals": approved_count + overridden_count,
        },
        "quality_flags": {
            "scanned_resumes": scanned_count,
            "quarantined_injections": injection_count,
            "keyword_stuffed": stuffed_count,
        },
        "total_jobs": total_jobs,
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "status": j.status,
                "openings": j.openings,
                "closed_count": j.closed_count,
                "deadline": j.deadline,
                "min_years": j.min_years,
                "version": j.version,
            }
            for j in jobs_list
        ],
        "recent_runs": [
            {
                "id": r.id,
                "job_id": r.job_id,
                "status": r.status,
                "current_state": r.current_state,
                "blind_mode": r.blind_mode,
                "created_at": r.created_at.isoformat(),
            }
            for r in recent_runs
        ],
        "models_health": models,
        "stack": _runtime_stack_info(),
    }


# --- Jobs ---
class JobCreate(BaseModel):
    title: str
    company: str = "Work Platform"
    location: str = "Remote"
    min_years: float = 0.0
    must_have_groups: list[list[str]] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    raw_text: str = ""
    openings: int = 2
    deadline: str = "Dec 30, 2026"
    status: str = "ongoing"


class JobUpdate(BaseModel):
    title: str | None = None
    min_years: float | None = None
    must_have_groups: list[list[str]] | None = None
    nice_to_have: list[str] | None = None
    raw_text: str | None = None
    status: str | None = None


def _job_to_dict(j: Job) -> dict[str, Any]:
    return {
        "id": j.id,
        "title": j.title,
        "company": j.company,
        "location": j.location,
        "min_years": j.min_years,
        "must_have_groups": json.loads(j.must_have_groups_json or "[]"),
        "nice_to_have": json.loads(j.nice_to_have_json or "[]"),
        "raw_text": j.raw_text,
        "criteria_provenance": json.loads(j.criteria_provenance_json or "[]"),
        "version": j.version,
        "status": j.status,
        "openings": j.openings,
        "closed_count": j.closed_count,
        "deadline": j.deadline,
        "created_at": j.created_at.isoformat(),
    }


@router.get("/jobs")
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Job).where(Job.org_id == user.org_id).order_by(Job.id.asc())).scalars().all()
    return {"jobs": [_job_to_dict(j) for j in rows]}


@router.post("/jobs", status_code=201)
def create_job(
    body: JobCreate,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    jid = f"J_{uuid.uuid4().hex[:8].upper()}"
    job = Job(
        id=jid,
        title=body.title,
        company=body.company,
        location=body.location,
        min_years=body.min_years,
        must_have_groups_json=json.dumps(body.must_have_groups),
        nice_to_have_json=json.dumps(body.nice_to_have),
        raw_text=body.raw_text or body.title,
        status=body.status,
        openings=body.openings,
        deadline=body.deadline,
        org_id=user.org_id,
    )
    db.add(job)
    record_audit_event(
        db,
        actor=user.username,
        actor_role=user.role,
        action="job_created",
        resource_type="job",
        resource_id=jid,
        after_state={"title": body.title},
    )
    db.commit()
    db.refresh(job)
    return _job_to_dict(job)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.execute(select(Job).where(Job.id == job_id, Job.org_id == user.org_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_to_dict(job)


@router.patch("/jobs/{job_id}")
def update_job(
    job_id: str,
    body: JobUpdate,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    job = db.execute(select(Job).where(Job.id == job_id, Job.org_id == user.org_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if body.title is not None:
        job.title = body.title
    if body.min_years is not None:
        job.min_years = body.min_years
    if body.must_have_groups is not None:
        job.must_have_groups_json = json.dumps(body.must_have_groups)
    if body.nice_to_have is not None:
        job.nice_to_have_json = json.dumps(body.nice_to_have)
    if body.raw_text is not None:
        job.raw_text = body.raw_text
    if body.status is not None:
        job.status = body.status
    job.version += 1
    db.commit()
    db.refresh(job)
    return _job_to_dict(job)


# --- Resumes / Upload / Erasure ---
def _resume_summary(r: Resume, include_raw_pii: bool = False) -> dict[str, Any]:
    return {
        "id": r.id,
        "filename": r.filename,
        "file_format": r.file_format,
        "is_scanned": r.is_scanned,
        "pages": r.pages,
        "has_injection": r.has_injection,
        "keyword_stuffed": r.keyword_stuffed,
        "stuffing_score": r.stuffing_score,
        "extractor_used": r.extractor_used,
        "display_name": r.name if include_raw_pii else f"Candidate {r.id}",
        "name": r.name if include_raw_pii else None,
        "email": r.email if include_raw_pii else "[MASKED]",
        "phone": r.phone if include_raw_pii else "[MASKED]",
        "location": r.location,
        "years_experience": r.years_experience,
        "skills_listed": json.loads(r.skills_listed_json or "[]"),
        "skills_evidenced": json.loads(r.skills_evidenced_json or "[]"),
        "quarantined_spans": json.loads(r.quarantined_spans_json or "[]"),
        "ingest_status": r.ingest_status,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/resumes")
def list_resumes(
    raw: bool = Query(False),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allow_raw = raw and user.role in ("admin", "recruiter", "approver")
    rows = (
        db.execute(
            select(Resume).where(Resume.org_id == user.org_id).order_by(Resume.created_at.desc()).offset(offset).limit(limit)
        )
        .scalars()
        .all()
    )
    total = db.execute(select(func.count(Resume.id)).where(Resume.org_id == user.org_id)).scalar_one()
    return {"total": total, "resumes": [_resume_summary(r, include_raw_pii=allow_raw) for r in rows]}


@router.post("/resumes/upload", status_code=202, dependencies=[Depends(rate_limit(limit=30, window_s=60))])
async def upload_resumes(
    files: list[UploadFile] = File(...),
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    max_bytes = 10 * 1024 * 1024
    results = []
    for f in files:
        fname = Path(f.filename or "resume.pdf").name
        ext = Path(fname).suffix.lower()
        if ext not in (".pdf", ".docx"):
            raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: .pdf, .docx")
        data = await f.read()
        if len(data) > max_bytes:
            raise HTTPException(status_code=413, detail=f"File '{fname}' exceeds 10MB limit")
        if ext == ".pdf" and not data.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail=f"File '{fname}' failed PDF magic-byte check")

        rid = f"R_UP_{uuid.uuid4().hex[:8].upper()}"
        dest = settings.uploads_dir / f"{rid}_{fname}"
        dest.write_bytes(data)

        row, _ = ingest_resume_to_db(db, file_path=dest, doc_id=rid, org_id=user.org_id)
        record_audit_event(
            db,
            actor=user.username,
            actor_role=user.role,
            action="resume_uploaded",
            resource_type="resume",
            resource_id=row.id,
            after_state={
                "filename": fname,
                "has_injection": row.has_injection,
                "keyword_stuffed": row.keyword_stuffed,
                "is_scanned": row.is_scanned,
            },
        )
        results.append(_resume_summary(row, include_raw_pii=True))
        if row.has_injection:
            emit_webhook_event(
                "injection_quarantined",
                {"resume_id": row.id, "filename": fname, "uploaded_by": user.username},
            )

    db.commit()
    return {"uploaded": len(results), "resumes": results}


@router.get("/resumes/{resume_id}")
def get_resume_detail(
    resume_id: str,
    raw: bool = Query(False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.execute(select(Resume).where(Resume.id == resume_id, Resume.org_id == user.org_id)).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    allow_raw = raw and user.role in ("admin", "recruiter", "approver")
    if raw and not allow_raw:
        raise HTTPException(status_code=403, detail="Role not authorized to view raw PII")
    data = _resume_summary(r, include_raw_pii=allow_raw)
    data["text"] = r.clean_text if allow_raw else r.masked_text
    data["jobs"] = json.loads(r.jobs_json or "[]")
    data["education"] = json.loads(r.education_json or "[]")
    data["skill_spans"] = json.loads(r.skill_spans_json or "[]")
    data["pii_detected"] = json.loads(r.pii_detected_json or "{}") if allow_raw else {"masked": True}
    return data


@router.delete("/resumes/{resume_id}")
def delete_resume_erasure(
    resume_id: str,
    reason: str = Query("Candidate erasure request"),
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    r = db.execute(select(Resume).where(Resume.id == resume_id, Resume.org_id == user.org_id)).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    return erase_candidate(db, resume_id=resume_id, actor=user.username, actor_role=user.role, reason=reason)


# --- Rankings & Agent State Machine Runs ---
class RankingCreateRequest(BaseModel):
    job_id: str
    blind_mode: bool = False
    max_iterations: int = 2
    max_wall_time_s: float = 120.0
    max_tokens: int = 50000


def _bg_execute_run(run_id: str) -> None:
    db = db_mod.SessionLocal()
    try:
        execute_ranking_run(db, run_id)
    finally:
        db.close()


@router.post("/rankings", status_code=202, dependencies=[Depends(rate_limit(limit=20, window_s=60))])
def start_ranking(
    body: RankingCreateRequest,
    background_tasks: BackgroundTasks,
    sync: bool = Query(False),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    if idempotency_key:
        existing = db.execute(
            select(RankingRun).where(RankingRun.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing:
            return {"run_id": existing.id, "job_id": existing.job_id, "status": existing.status, "idempotent": True}

    job = db.execute(select(Job).where(Job.id == body.job_id, Job.org_id == user.org_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    run_id = f"run_{uuid.uuid4().hex[:12]}"
    run = RankingRun(
        id=run_id,
        job_id=job.id,
        status="PLANNED",
        current_state="PLANNED",
        max_iterations=body.max_iterations,
        max_wall_time_s=body.max_wall_time_s,
        max_tokens=body.max_tokens,
        idempotency_key=idempotency_key,
        blind_mode=body.blind_mode,
        created_by=user.username,
        org_id=user.org_id,
    )
    db.add(run)
    record_audit_event(
        db,
        actor=user.username,
        actor_role=user.role,
        action="ranking_started",
        resource_type="ranking_run",
        resource_id=run_id,
        after_state={"job_id": job.id, "blind_mode": body.blind_mode},
    )
    db.commit()

    if sync:
        execute_ranking_run(db, run_id)
        db.refresh(run)
        return {"run_id": run.id, "job_id": run.job_id, "status": run.status}

    background_tasks.add_task(_bg_execute_run, run_id)
    return {"run_id": run.id, "job_id": run.job_id, "status": run.status}


@router.get("/rankings")
def list_rankings(
    job_id: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(RankingRun).where(RankingRun.org_id == user.org_id)
    if job_id:
        stmt = stmt.where(RankingRun.job_id == job_id)
    runs = db.execute(stmt.order_by(RankingRun.created_at.desc())).scalars().all()
    return {
        "runs": [
            {
                "id": r.id,
                "job_id": r.job_id,
                "status": r.status,
                "current_state": r.current_state,
                "blind_mode": r.blind_mode,
                "index_version": r.index_version,
                "scoring_config_version": r.scoring_config_version,
                "model_ids_used": json.loads(r.model_ids_used_json or "[]"),
                "tokens_used": r.tokens_used,
                "created_by": r.created_by,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }


@router.get("/rankings/{run_id}")
def get_ranking_detail(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == user.org_id)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Ranking run not found")

    rows = (
        db.execute(select(RankedCandidate).where(RankedCandidate.run_id == run_id).order_by(RankedCandidate.rank.asc()))
        .scalars()
        .all()
    )
    resumes_by_id = {
        r.id: r
        for r in db.execute(select(Resume).where(Resume.org_id == user.org_id)).scalars().all()
    }

    candidates = []
    for rc in rows:
        res = resumes_by_id.get(rc.resume_id)
        display_name = (
            f"Candidate {rc.resume_id}"
            if run.blind_mode
            else ((res.name if res and res.name else None) or rc.resume_id)
        )
        candidates.append(
            {
                "id": rc.id,
                "rank": rc.rank,
                "resume_id": rc.resume_id,
                "display_name": display_name,
                "years_experience": res.years_experience if res else 0.0,
                "overall_score": rc.overall_score,
                "subscores": json.loads(rc.subscores_json),
                "must_have_gaps": json.loads(rc.must_have_gaps_json),
                "flags": json.loads(rc.flags_json),
                "decision_status": rc.decision_status,
                "model_ids_used": json.loads(run.model_ids_used_json or "[]"),
                "explanation": json.loads(rc.explanation_json),
                "resume_text": (res.masked_text if run.blind_mode else res.clean_text) if res else "",
                "quarantined_spans": json.loads(res.quarantined_spans_json or "[]") if res else [],
            }
        )

    return {
        "run": {
            "id": run.id,
            "job_id": run.job_id,
            "status": run.status,
            "current_state": run.current_state,
            "blind_mode": run.blind_mode,
            "index_version": run.index_version,
            "scoring_config_version": run.scoring_config_version,
            "model_ids_used": json.loads(run.model_ids_used_json or "[]"),
            "tokens_used": run.tokens_used,
            "error_message": run.error_message,
            "created_at": run.created_at.isoformat(),
        },
        "candidates": candidates,
    }


@router.get("/runs/{run_id}/trace")
def get_run_trace(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == user.org_id)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Ranking run not found")
    traces = (
        db.execute(select(AgentTrace).where(AgentTrace.run_id == run_id).order_by(AgentTrace.step_index.asc()))
        .scalars()
        .all()
    )
    return {
        "run_id": run_id,
        "status": run.status,
        "current_state": run.current_state,
        "steps": [
            {
                "step_index": t.step_index,
                "state": t.state,
                "agent_name": t.agent_name,
                "input_hash": t.input_hash,
                "output_summary": json.loads(t.output_summary_json or "{}"),
                "tool_calls": json.loads(t.tool_calls_json or "[]"),
                "model_ids": json.loads(t.model_ids_json or "[]"),
                "latency_ms": t.latency_ms,
                "tokens": t.tokens,
                "cost_usd": t.cost_usd,
                "error": t.error,
                "created_at": t.created_at.isoformat(),
            }
            for t in traces
        ],
    }


# --- Approvals (Human-in-the-loop) ---
class ProposeApprovalRequest(BaseModel):
    run_id: str
    job_id: str
    resume_id: str
    proposed_action: str = "reject"
    reason: str


class DecideApprovalRequest(BaseModel):
    decision: str  # "approved" | "overridden"
    reason: str


@router.post("/approvals", status_code=201)
def create_approval(
    body: ProposeApprovalRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    apr = propose_adverse_action(
        db,
        run_id=body.run_id,
        job_id=body.job_id,
        resume_id=body.resume_id,
        proposed_action=body.proposed_action,
        reason=body.reason,
        proposer=user,
    )
    emit_webhook_event(
        "approval_proposed",
        {"approval_id": apr.id, "job_id": apr.job_id, "resume_id": apr.resume_id, "action": apr.proposed_action},
    )
    return {
        "id": apr.id,
        "run_id": apr.run_id,
        "job_id": apr.job_id,
        "resume_id": apr.resume_id,
        "candidate_name": apr.candidate_name,
        "proposed_action": apr.proposed_action,
        "status": apr.status,
        "reason": apr.reason,
        "proposed_by": apr.proposed_by,
        "created_at": apr.created_at.isoformat(),
    }


@router.get("/approvals")
def list_approvals(
    status_filter: str | None = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Approval).where(Approval.org_id == user.org_id)
    if status_filter:
        stmt = stmt.where(Approval.status == status_filter)
    rows = db.execute(stmt.order_by(Approval.created_at.desc())).scalars().all()
    return {
        "approvals": [
            {
                "id": a.id,
                "run_id": a.run_id,
                "job_id": a.job_id,
                "resume_id": a.resume_id,
                "candidate_name": a.candidate_name,
                "proposed_action": a.proposed_action,
                "status": a.status,
                "reason": a.reason,
                "proposed_by": a.proposed_by,
                "decided_by": a.decided_by,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post("/approvals/{approval_id}/decide")
def decide_approval_endpoint(
    approval_id: str,
    body: DecideApprovalRequest,
    user: User = Depends(require_roles("approver", "admin")),
    db: Session = Depends(get_db),
):
    apr = decide_approval(
        db,
        approval_id=approval_id,
        decision=body.decision,
        reason=body.reason,
        approver=user,
    )
    return {
        "id": apr.id,
        "status": apr.status,
        "decided_by": apr.decided_by,
        "decided_at": apr.decided_at.isoformat() if apr.decided_at else None,
        "reason": apr.reason,
    }


# --- Model Registry ---
@router.get("/models")
def api_list_models(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"models": [m.model_dump() for m in list_models(db)], "stack": _runtime_stack_info()}


@router.get("/models/{model_id:path}/card")
def api_model_card(model_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    card = get_model_card(db, model_id)
    if not card:
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
    return card.model_dump()


# --- Audit Log ---
@router.get("/audit")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(require_roles("auditor", "approver", "recruiter", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(AuditLog).order_by(AuditLog.seq.desc()).limit(limit)).scalars().all()
    return {
        "entries": [
            {
                "seq": r.seq,
                "id": r.id,
                "actor": r.actor,
                "actor_role": r.actor_role,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "reason": r.reason,
                "model_ids": json.loads(r.model_ids_json or "[]"),
                "before_state": json.loads(r.before_state_json) if r.before_state_json else None,
                "after_state": json.loads(r.after_state_json) if r.after_state_json else None,
                "prev_hash": r.prev_hash,
                "entry_hash": r.entry_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/audit/verify")
def api_verify_audit(
    user: User = Depends(require_roles("auditor", "approver", "recruiter", "admin")),
    db: Session = Depends(get_db),
):
    return verify_audit_chain(db)


# --- Eval results & Scoring config ---
@router.get("/eval/results")
def api_eval_results(user: User = Depends(get_current_user)):
    settings = get_settings()
    summary_json = settings.eval_results_dir / "summary.json"
    if not summary_json.exists():
        return {"available": False, "message": "No evaluation results yet — run `make eval`."}
    return {"available": True, **json.loads(summary_json.read_text(encoding="utf-8"))}


@router.get("/config/scoring")
def api_scoring_config(user: User = Depends(get_current_user)):
    return load_scoring_config()


# --- Expansion Phase E1: Advisory Agents (JDAdvisor, Interviewer, RecruiterBrief) ---
@router.post("/jobs/{job_id}/advise")
def advise_job_criteria(
    job_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    job = db.execute(select(Job).where(Job.id == job_id, Job.org_id == user.org_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JDAdvisorAgent().run(db, job=job, actor=user)


def _load_ranked_context(db: Session, run_id: str, resume_id: str, org_id: str):
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == org_id)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Ranking run not found")
    job = db.execute(select(Job).where(Job.id == run.job_id)).scalar_one_or_none()
    rc = db.execute(
        select(RankedCandidate).where(RankedCandidate.run_id == run_id, RankedCandidate.resume_id == resume_id)
    ).scalar_one_or_none()
    res = db.execute(select(Resume).where(Resume.id == resume_id, Resume.org_id == org_id)).scalar_one_or_none()
    if not job or not rc or not res:
        raise HTTPException(status_code=404, detail="Ranked candidate or job not found")
    return run, job, rc, res


@router.post("/rankings/{run_id}/candidates/{resume_id}/interview-kit")
def generate_interview_kit(
    run_id: str,
    resume_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    run, job, rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    return InterviewerAgent().run(db, run=run, job=job, rc=rc, resume=res, actor=user)


@router.post("/rankings/{run_id}/candidates/{resume_id}/brief")
def generate_recruiter_brief(
    run_id: str,
    resume_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    run, job, rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    return RecruiterBriefAgent().run(db, run=run, job=job, rc=rc, resume=res, actor=user)


# --- Expansion Phase E2: Live SSE Agent Progress + Side-by-Side Comparison ---
def _user_from_token_or_header(token: str | None, authorization: str | None, db: Session) -> User:
    raw_tok = token
    if not raw_tok and authorization and authorization.lower().startswith("bearer "):
        raw_tok = authorization.split(" ", 1)[1].strip()
    if not raw_tok:
        raise HTTPException(status_code=401, detail="Authentication token required")
    payload = decode_token(raw_tok)
    user = db.execute(select(User).where(User.username == payload.get("sub"))).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid user")
    return user


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    token: str | None = Query(None),
    authorization: str | None = Header(default=None),
):
    db_auth = db_mod.SessionLocal()
    try:
        user = _user_from_token_or_header(token, authorization, db_auth)
        run = db_auth.execute(
            select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == user.org_id)
        ).scalar_one_or_none()
        if not run:
            raise HTTPException(status_code=404, detail="Ranking run not found")
    finally:
        db_auth.close()

    async def _event_gen():
        seen_steps = -1
        last_state = None
        for _ in range(240):  # up to ~84s max stream
            db = db_mod.SessionLocal()
            try:
                run_row = db.execute(select(RankingRun).where(RankingRun.id == run_id)).scalar_one_or_none()
                if not run_row:
                    break
                traces = (
                    db.execute(
                        select(AgentTrace)
                        .where(AgentTrace.run_id == run_id, AgentTrace.step_index > seen_steps)
                        .order_by(AgentTrace.step_index.asc())
                    )
                    .scalars()
                    .all()
                )
                for tr in traces:
                    seen_steps = tr.step_index
                    payload = {
                        "step_index": tr.step_index,
                        "state": tr.state,
                        "agent_name": tr.agent_name,
                        "latency_ms": tr.latency_ms,
                        "tokens": tr.tokens,
                        "output_summary": json.loads(tr.output_summary_json or "{}"),
                    }
                    yield f"event: step\ndata: {json.dumps(payload)}\n\n"

                if run_row.current_state != last_state:
                    last_state = run_row.current_state
                    yield f"event: state\ndata: {json.dumps({'run_id': run_id, 'state': last_state})}\n\n"

                if run_row.current_state in TERMINAL_STATES:
                    yield f"event: done\ndata: {json.dumps({'run_id': run_id, 'status': run_row.status})}\n\n"
                    break
            finally:
                db.close()
            await asyncio.sleep(0.35)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


class CompareRequest(BaseModel):
    resume_ids: list[str] = Field(min_length=2, max_length=4)


@router.post("/rankings/{run_id}/compare")
def compare_candidates(
    run_id: str,
    body: CompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == user.org_id)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Ranking run not found")

    rcs = (
        db.execute(
            select(RankedCandidate)
            .where(RankedCandidate.run_id == run_id, RankedCandidate.resume_id.in_(body.resume_ids))
            .order_by(RankedCandidate.rank.asc())
        )
        .scalars()
        .all()
    )
    if len(rcs) < 2:
        raise HTTPException(status_code=400, detail="At least 2 candidates from this run are required for comparison")

    res_map = {
        r.id: r
        for r in db.execute(select(Resume).where(Resume.id.in_([x.resume_id for x in rcs]))).scalars().all()
    }

    candidates = []
    all_criteria: list[str] = []
    for rc in rcs:
        res = res_map.get(rc.resume_id)
        exp = json.loads(rc.explanation_json)
        sub = json.loads(rc.subscores_json)
        crit_map = {c["criterion"]: c["status"] for c in exp.get("criteria", [])}
        for cname in crit_map:
            if cname not in all_criteria:
                all_criteria.append(cname)
        display_name = f"Candidate {rc.resume_id}" if run.blind_mode else ((res.name if res and res.name else None) or rc.resume_id)
        candidates.append(
            {
                "rank": rc.rank,
                "resume_id": rc.resume_id,
                "display_name": display_name,
                "overall_score": rc.overall_score,
                "years_experience": res.years_experience if res else 0.0,
                "subscores": sub,
                "must_have_gaps": json.loads(rc.must_have_gaps_json),
                "skills_evidenced": json.loads(res.skills_evidenced_json or "[]") if res else [],
                "skills_listed": json.loads(res.skills_listed_json or "[]") if res else [],
                "criteria_status": crit_map,
                "decision_status": rc.decision_status,
            }
        )

    matrix = []
    for cname in all_criteria:
        matrix.append(
            {
                "criterion": cname,
                "statuses": {c["resume_id"]: c["criteria_status"].get(cname, "gap") for c in candidates},
            }
        )

    leader = candidates[0]
    deltas = []
    for challenger in candidates[1:]:
        score_diff = round((leader["overall_score"] - challenger["overall_score"]) * 100.0, 1)
        must_diff = round((leader["subscores"]["must_have_coverage"] - challenger["subscores"]["must_have_coverage"]) * 100.0, 1)
        ev_diff = round((leader["subscores"]["evidence_strength"] - challenger["subscores"]["evidence_strength"]) * 100.0, 1)
        deltas.append(
            f"#{leader['rank']} {leader['display_name']} leads #{challenger['rank']} {challenger['display_name']} "
            f"by +{score_diff} pts (must-have {must_diff:+.1f}%, evidence strength {ev_diff:+.1f}%)."
        )

    return {
        "run_id": run_id,
        "job_id": run.job_id,
        "candidates": candidates,
        "criteria_matrix": matrix,
        "pairwise_summary": deltas,
    }


# --- Expansion Phase E3: Visual PDF Page Render + Ingestion Intelligence ---
@router.get("/resumes/{resume_id}/page/{page_num}")
def render_resume_pdf_page(
    resume_id: str,
    page_num: int,
    token: str | None = Query(None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    user = _user_from_token_or_header(token, authorization, db)
    r = db.execute(select(Resume).where(Resume.id == resume_id, Resume.org_id == user.org_id)).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    fpath = Path(r.file_path)
    if fpath.suffix.lower() != ".pdf" or not fpath.exists():
        raise HTTPException(status_code=400, detail="Visual page rendering is available for PDF resumes only")
    doc = fitz.open(str(fpath))
    try:
        if page_num < 1 or page_num > len(doc):
            raise HTTPException(status_code=404, detail=f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        pw, ph = page.rect.width, page.rect.height
        pix = page.get_pixmap(dpi=150)
        png_bytes = pix.tobytes("png")
    finally:
        doc.close()

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "X-Page-Width": str(round(pw, 2)),
            "X-Page-Height": str(round(ph, 2)),
            "Access-Control-Expose-Headers": "X-Page-Width, X-Page-Height",
        },
    )


@router.get("/resumes/{resume_id}/intelligence")
def get_resume_intelligence(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return analyze_resume_intelligence(db, resume_id=resume_id, org_id=user.org_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- Phase E4: Natural-Language Search & What-If Simulator ---
class NLSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=25, ge=1, le=100)


@router.post("/resumes/search")
def search_resumes_nl(
    body: NLSearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TalentSearchAgent().search(db, query=body.query, org_id=user.org_id, limit=body.limit)


class WhatIfSimulateRequest(BaseModel):
    weights_override: dict[str, float] | None = None
    relaxed_must_have_groups: list[list[str]] | None = None
    additional_nice_to_have: list[str] | None = None
    min_years_override: float | None = None


@router.post("/rankings/{run_id}/simulate")
def simulate_ranking_whatif(
    run_id: str,
    body: WhatIfSimulateRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    run = db.execute(select(RankingRun).where(RankingRun.id == run_id, RankingRun.org_id == user.org_id)).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Ranking run not found")
    job = db.execute(select(Job).where(Job.id == run.job_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return simulate_what_if_ranking(
        db,
        run=run,
        job=job,
        weights_override=body.weights_override,
        relaxed_must_have_groups=body.relaxed_must_have_groups,
        additional_nice_to_have=body.additional_nice_to_have,
        min_years_override=body.min_years_override,
    )


# --- Phase E5: Public-Benefit Candidate Agents (Readability, Feedback, Mobility, Transparency) ---
@router.post("/candidate-portal/readability", dependencies=[Depends(rate_limit(limit=30, window_s=60))])
async def public_readability_check(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    fname = Path(file.filename or "resume.pdf").name
    ext = Path(fname).suffix.lower()
    if ext not in (".pdf", ".docx"):
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: .pdf, .docx")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 10MB limit")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File failed PDF magic-byte check")
    return ResumeReadabilityAgent().inspect_bytes(db, filename=fname, content=data, org_id="default-org")


@router.get("/candidate-portal/jobs")
def public_fair_jobs_board(db: Session = Depends(get_db)):
    rows = db.execute(select(Job).where(Job.status != "closed").order_by(Job.id.asc())).scalars().all()
    return {
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "min_years": j.min_years,
                "must_have_groups": json.loads(j.must_have_groups_json or "[]"),
                "nice_to_have": json.loads(j.nice_to_have_json or "[]"),
                "openings": j.openings,
                "deadline": j.deadline,
            }
            for j in rows
        ]
    }


@router.post("/candidate-portal/apply", status_code=201, dependencies=[Depends(rate_limit(limit=20, window_s=60))])
async def public_apply_to_job(
    job_id: str = Form(...),
    full_name: str = Form(...),
    email: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    job = db.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
    if not job or job.status == "closed":
        raise HTTPException(status_code=404, detail=f"Open job '{job_id}' not found")

    fname = Path(file.filename or "application.pdf").name
    ext = Path(fname).suffix.lower()
    if ext not in (".pdf", ".docx"):
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: .pdf, .docx")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 10MB limit")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File failed PDF magic-byte check")

    settings = get_settings()
    rid = f"R_APP_{uuid.uuid4().hex[:8].upper()}"
    save_path = settings.uploads_dir / f"{rid}_{fname}"
    save_path.write_bytes(data)

    row, parsed = ingest_resume_to_db(db, file_path=save_path, doc_id=rid, org_id=job.org_id)
    if full_name.strip():
        row.name = full_name.strip()
    if email.strip():
        row.email = email.strip()

    pipe = CandidatePipeline(
        id=f"pipe_{uuid.uuid4().hex[:14]}",
        job_id=job.id,
        resume_id=row.id,
        run_id=None,
        stage="applied",
        notes=f"Self-applied via Public Candidate Portal ({fname})",
        owner="candidate-portal",
        org_id=job.org_id,
    )
    db.add(pipe)

    queue_outbox_email(
        db,
        job_id=job.id,
        resume_id=row.id,
        run_id=None,
        recipient_email=row.email or email.strip(),
        recipient_name=row.name or full_name.strip(),
        subject=f"Application received for {job.title} ({job.id})",
        body=(
            f"Hello {row.name or full_name.strip()},\n\n"
            f"We received your application for {job.title} at {job.company}.\n"
            f"Your application tracking reference ID is: {row.id}\n\n"
            "Human Oversight Guarantee: Automated screening only surfaces verifiable resume evidence; "
            "no rejection or offer is finalized without human review.\n"
        ),
        category="feedback",
        created_by="candidate-portal",
        org_id=job.org_id,
    )
    record_audit_event(
        db,
        actor="candidate-portal",
        actor_role="public",
        action="candidate_self_applied",
        resource_type="pipeline",
        resource_id=pipe.id,
        reason=f"Public application submitted for job {job.id}",
        after_state={"job_id": job.id, "resume_id": row.id, "stage": "applied"},
    )
    db.commit()

    readability = ResumeReadabilityAgent().inspect_bytes(db, filename=fname, content=data, org_id=job.org_id)
    return {
        "application_id": pipe.id,
        "resume_id": row.id,
        "job_id": job.id,
        "job_title": job.title,
        "stage": "applied",
        "readability_score": readability["readability_score"],
        "evidenced_skills_count": len(parsed.skills_evidenced),
        "has_injection": row.has_injection,
        "transparency_summary": "Application recorded. Use your Resume ID to track stage transitions or request erasure.",
    }


@router.get("/candidate-portal/status/{resume_id}")
def public_application_status(resume_id: str, db: Session = Depends(get_db)):
    resume = db.execute(select(Resume).where(Resume.id == resume_id)).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail=f"Application '{resume_id}' not found")
    pipes = (
        db.execute(select(CandidatePipeline).where(CandidatePipeline.resume_id == resume_id).order_by(CandidatePipeline.updated_at.desc()))
        .scalars()
        .all()
    )
    jobs_map = {j.id: j for j in db.execute(select(Job).where(Job.org_id == resume.org_id)).scalars().all()}
    return {
        "resume_id": resume.id,
        "submitted_at": resume.created_at.isoformat(),
        "extractor_used": resume.extractor_used,
        "is_scanned": resume.is_scanned,
        "has_injection": resume.has_injection,
        "applications": [
            {
                "application_id": p.id,
                "job_id": p.job_id,
                "job_title": jobs_map[p.job_id].title if p.job_id in jobs_map else p.job_id,
                "company": jobs_map[p.job_id].company if p.job_id in jobs_map else "",
                "stage": p.stage,
                "updated_at": p.updated_at.isoformat(),
            }
            for p in pipes
        ],
        "human_oversight": "Final hiring or rejection decisions always require human approver sign-off.",
    }


@router.get("/privacy/retention-report")
def api_retention_report(
    retention_days: int | None = Query(None, ge=1, le=3650),
    user: User = Depends(require_roles("admin", "auditor", "approver")),
    db: Session = Depends(get_db),
):
    return build_retention_report(db, org_id=user.org_id, retention_days=retention_days)


@router.post("/privacy/retention-purge")
def api_retention_purge(
    dry_run: bool = Query(True),
    retention_days: int | None = Query(None, ge=1, le=3650),
    user: User = Depends(require_roles("admin", "approver")),
    db: Session = Depends(get_db),
):
    return execute_retention_purge(
        db,
        org_id=user.org_id,
        actor=user.username,
        actor_role=user.role,
        retention_days=retention_days,
        dry_run=dry_run,
    )


@router.post("/rankings/{run_id}/candidates/{resume_id}/feedback")
def generate_candidate_feedback(
    run_id: str,
    resume_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    run, job, rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    return CandidateFeedbackAgent().run(db, run=run, job=job, rc=rc, resume=res, actor=user)


@router.post("/rankings/{run_id}/candidates/{resume_id}/mobility")
def generate_candidate_mobility(
    run_id: str,
    resume_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    run, job, rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    return MobilityMatcherAgent().run(db, run=run, job=job, rc=rc, resume=res, actor=user)


@router.post("/rankings/{run_id}/candidates/{resume_id}/transparency-notice")
def generate_transparency_notice(
    run_id: str,
    resume_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin", "auditor")),
    db: Session = Depends(get_db),
):
    run, job, rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    return TransparencyNoticeAgent().run(db, run=run, job=job, rc=rc, resume=res, actor=user)


# --- Phase E6: Algorithmic Fairness Audit (Blind vs. Standard) ---
@router.post("/jobs/{job_id}/fairness-audit")
def run_job_fairness_audit(
    job_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin", "auditor")),
    db: Session = Depends(get_db),
):
    job = db.execute(select(Job).where(Job.id == job_id, Job.org_id == user.org_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return FairnessAuditAgent().run(db, job=job, actor=user)


@router.get("/jobs/{job_id}/fairness-audits")
def list_job_fairness_audits(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(FairnessAuditRecord)
            .where(FairnessAuditRecord.job_id == job_id, FairnessAuditRecord.org_id == user.org_id)
            .order_by(FairnessAuditRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    return {
        "audits": [
            {
                "id": a.id,
                "job_id": a.job_id,
                "spearman_rho": a.spearman_rho,
                "kendall_tau": a.kendall_tau,
                "top10_overlap": a.top10_overlap,
                "max_rank_shift": a.max_rank_shift,
                "flagged_shifts": json.loads(a.flagged_shifts_json or "[]"),
                "status": a.status,
                "summary": a.summary,
                "audited_by": a.audited_by,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


# --- Phase E7: Kanban Stage Pipeline & Interview Scorecards ---
VALID_STAGES = ("applied", "screened", "technical_interview", "final_interview", "offer", "hired", "rejected_approved")


class PipelineMoveRequest(BaseModel):
    job_id: str
    resume_id: str
    stage: str
    run_id: str | None = None
    notes: str = ""


@router.get("/pipeline")
def list_pipeline_board(
    job_id: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CandidatePipeline).where(CandidatePipeline.org_id == user.org_id)
    if job_id:
        stmt = stmt.where(CandidatePipeline.job_id == job_id)
    rows = db.execute(stmt.order_by(CandidatePipeline.updated_at.desc())).scalars().all()
    res_map = {r.id: r for r in db.execute(select(Resume).where(Resume.org_id == user.org_id)).scalars().all()}
    job_map = {j.id: j for j in db.execute(select(Job).where(Job.org_id == user.org_id)).scalars().all()}
    fb_counts: dict[str, int] = defaultdict(int)
    for fb in db.execute(select(InterviewFeedback).where(InterviewFeedback.org_id == user.org_id)).scalars().all():
        fb_counts[f"{fb.job_id}:{fb.resume_id}"] += 1

    return {
        "stages": list(VALID_STAGES),
        "items": [
            {
                "id": p.id,
                "job_id": p.job_id,
                "job_title": job_map[p.job_id].title if p.job_id in job_map else p.job_id,
                "resume_id": p.resume_id,
                "candidate_name": (res_map[p.resume_id].name or p.resume_id) if p.resume_id in res_map else p.resume_id,
                "years_experience": res_map[p.resume_id].years_experience if p.resume_id in res_map else 0.0,
                "run_id": p.run_id,
                "stage": p.stage,
                "notes": p.notes,
                "owner": p.owner,
                "scorecard_count": fb_counts.get(f"{p.job_id}:{p.resume_id}", 0),
                "updated_at": p.updated_at.isoformat(),
            }
            for p in rows
        ],
    }


@router.post("/pipeline/move")
def move_pipeline_stage(
    body: PipelineMoveRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    if body.stage not in VALID_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid stage '{body.stage}'. Allowed: {VALID_STAGES}")
    if body.stage in ("offer", "rejected_approved") and body.run_id:
        try:
            guard_no_direct_adverse_status(
                db, body.run_id, body.resume_id, "approved_offer" if body.stage == "offer" else "approved_reject"
            )
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    existing = db.execute(
        select(CandidatePipeline).where(
            CandidatePipeline.job_id == body.job_id,
            CandidatePipeline.resume_id == body.resume_id,
            CandidatePipeline.org_id == user.org_id,
        )
    ).scalar_one_or_none()
    if existing:
        prev = existing.stage
        existing.stage = body.stage
        if body.notes:
            existing.notes = body.notes
        if body.run_id:
            existing.run_id = body.run_id
        existing.owner = user.username
        item = existing
    else:
        prev = None
        item = CandidatePipeline(
            id=f"pip_{uuid.uuid4().hex[:12]}",
            job_id=body.job_id,
            resume_id=body.resume_id,
            run_id=body.run_id,
            stage=body.stage,
            notes=body.notes,
            owner=user.username,
            org_id=user.org_id,
        )
        db.add(item)

    record_audit_event(
        db,
        actor=user.username,
        actor_role=user.role,
        action="pipeline_stage_moved",
        resource_type="pipeline",
        resource_id=f"{body.job_id}:{body.resume_id}",
        before_state={"stage": prev},
        after_state={"stage": body.stage},
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "job_id": item.job_id,
        "resume_id": item.resume_id,
        "run_id": item.run_id,
        "stage": item.stage,
        "notes": item.notes,
        "owner": item.owner,
    }


class ScorecardCreateRequest(BaseModel):
    overall_rating: int = Field(ge=1, le=5)
    recommendation: str = "yes"  # strong_yes|yes|mixed|no
    question_scores: list[dict[str, Any]] = Field(default_factory=list)
    notes: str = ""


@router.post("/rankings/{run_id}/candidates/{resume_id}/scorecard", status_code=201)
def submit_interview_scorecard(
    run_id: str,
    resume_id: str,
    body: ScorecardCreateRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    if body.recommendation not in ("strong_yes", "yes", "mixed", "no"):
        raise HTTPException(status_code=400, detail="recommendation must be strong_yes, yes, mixed, or no")
    run, job, _rc, res = _load_ranked_context(db, run_id, resume_id, user.org_id)
    fb = InterviewFeedback(
        id=f"fb_{uuid.uuid4().hex[:12]}",
        run_id=run.id,
        job_id=job.id,
        resume_id=res.id,
        interviewer=user.username,
        overall_rating=body.overall_rating,
        recommendation=body.recommendation,
        question_scores_json=json.dumps(body.question_scores),
        notes=body.notes.strip(),
        org_id=user.org_id,
    )
    db.add(fb)
    record_audit_event(
        db,
        actor=user.username,
        actor_role=user.role,
        action="scorecard_submitted",
        resource_type="ranked_candidate",
        resource_id=f"{run.id}:{res.id}",
        after_state={"overall_rating": body.overall_rating, "recommendation": body.recommendation},
    )
    db.commit()
    db.refresh(fb)
    return {
        "id": fb.id,
        "run_id": fb.run_id,
        "job_id": fb.job_id,
        "resume_id": fb.resume_id,
        "interviewer": fb.interviewer,
        "overall_rating": fb.overall_rating,
        "recommendation": fb.recommendation,
        "question_scores": json.loads(fb.question_scores_json),
        "notes": fb.notes,
        "created_at": fb.created_at.isoformat(),
    }


@router.get("/resumes/{resume_id}/scorecards")
def list_candidate_scorecards(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(InterviewFeedback)
            .where(InterviewFeedback.resume_id == resume_id, InterviewFeedback.org_id == user.org_id)
            .order_by(InterviewFeedback.created_at.desc())
        )
        .scalars()
        .all()
    )
    return {
        "scorecards": [
            {
                "id": fb.id,
                "run_id": fb.run_id,
                "job_id": fb.job_id,
                "resume_id": fb.resume_id,
                "interviewer": fb.interviewer,
                "overall_rating": fb.overall_rating,
                "recommendation": fb.recommendation,
                "question_scores": json.loads(fb.question_scores_json or "[]"),
                "notes": fb.notes,
                "created_at": fb.created_at.isoformat(),
            }
            for fb in rows
        ]
    }


# --- Phase E8: Human-Approved Comms Outbox & Webhook Alerts ---
class OutboxQueueRequest(BaseModel):
    job_id: str | None = None
    resume_id: str | None = None
    run_id: str | None = None
    recipient_email: str = "[MASKED]"
    recipient_name: str = "Candidate"
    subject: str
    body: str
    category: str = "outreach"


@router.get("/outbox")
def list_outbox_messages(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(select(EmailOutbox).where(EmailOutbox.org_id == user.org_id).order_by(EmailOutbox.created_at.desc()))
        .scalars()
        .all()
    )
    return {"messages": [serialize_outbox(m) for m in rows]}


@router.post("/outbox/queue", status_code=201)
def api_queue_outbox(
    body: OutboxQueueRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    email_to = body.recipient_email
    cand_name = body.recipient_name
    if body.resume_id:
        res = db.execute(select(Resume).where(Resume.id == body.resume_id, Resume.org_id == user.org_id)).scalar_one_or_none()
        if res:
            email_to = res.email or email_to
            cand_name = res.name or cand_name
    msg = queue_outbox_email(
        db,
        job_id=body.job_id,
        resume_id=body.resume_id,
        run_id=body.run_id,
        recipient_email=email_to,
        recipient_name=cand_name,
        subject=body.subject,
        body=body.body,
        category=body.category,
        created_by=user,
    )
    return serialize_outbox(msg)


@router.post("/outbox/{msg_id}/dispatch")
def api_dispatch_outbox(
    msg_id: str,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    msg = dispatch_outbox_email(db, msg_id=msg_id, dispatcher=user)
    return serialize_outbox(msg)


# --- Phase E9: Live Human QREL Feedback & Real-World Eval ---
class HumanQrelRequest(BaseModel):
    job_id: str
    resume_id: str
    label: int = Field(ge=0, le=3)
    note: str = ""


@router.post("/eval/qrels")
def upsert_human_qrel(
    body: HumanQrelRequest,
    user: User = Depends(require_roles("recruiter", "approver", "admin")),
    db: Session = Depends(get_db),
):
    existing = db.execute(
        select(HumanQrel).where(
            HumanQrel.job_id == body.job_id,
            HumanQrel.resume_id == body.resume_id,
            HumanQrel.org_id == user.org_id,
        )
    ).scalar_one_or_none()
    if existing:
        existing.label = body.label
        existing.note = body.note
        existing.rated_by = user.username
        row = existing
    else:
        row = HumanQrel(
            id=f"qrel_{uuid.uuid4().hex[:12]}",
            job_id=body.job_id,
            resume_id=body.resume_id,
            label=body.label,
            note=body.note,
            rated_by=user.username,
            org_id=user.org_id,
        )
        db.add(row)
    record_audit_event(
        db,
        actor=user.username,
        actor_role=user.role,
        action="human_qrel_rated",
        resource_type="qrel",
        resource_id=f"{body.job_id}:{body.resume_id}",
        after_state={"label": body.label},
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "job_id": row.job_id,
        "resume_id": row.resume_id,
        "label": row.label,
        "rated_by": row.rated_by,
        "metrics": compute_human_qrel_metrics(db, org_id=user.org_id),
    }


@router.get("/eval/qrels")
def list_human_qrels(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(HumanQrel).where(HumanQrel.org_id == user.org_id).order_by(HumanQrel.created_at.desc())).scalars().all()
    return {
        "qrels": [
            {
                "id": q.id,
                "job_id": q.job_id,
                "resume_id": q.resume_id,
                "label": q.label,
                "note": q.note,
                "rated_by": q.rated_by,
                "created_at": q.created_at.isoformat(),
            }
            for q in rows
        ],
        "metrics": compute_human_qrel_metrics(db, org_id=user.org_id),
    }
