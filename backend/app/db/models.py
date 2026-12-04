from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from backend.app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True)
    username = Column(String(120), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=False)
    full_name = Column(String(200), nullable=False)
    role = Column(String(32), nullable=False, default="recruiter")  # admin|recruiter|approver|auditor
    hashed_password = Column(String(255), nullable=False)
    org_id = Column(String(64), nullable=False, default="default-org")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String(64), primary_key=True)
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False, default="Work Platform")
    location = Column(String(255), nullable=False, default="Remote")
    min_years = Column(Float, nullable=False, default=0.0)
    must_have_groups_json = Column(Text, nullable=False, default="[]")
    nice_to_have_json = Column(Text, nullable=False, default="[]")
    raw_text = Column(Text, nullable=False, default="")
    criteria_provenance_json = Column(Text, nullable=False, default="[]")
    version = Column(Integer, nullable=False, default=1)
    status = Column(String(32), nullable=False, default="ongoing")  # ongoing|review|closed
    openings = Column(Integer, nullable=False, default=2)
    closed_count = Column(Integer, nullable=False, default=0)
    deadline = Column(String(64), nullable=False, default="Dec 30, 2026")
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(String(64), primary_key=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    file_format = Column(String(32), nullable=False)
    is_scanned = Column(Boolean, nullable=False, default=False)
    pages = Column(Integer, nullable=False, default=1)
    clean_text = Column(Text, nullable=False, default="")
    masked_text = Column(Text, nullable=False, default="")
    line_metas_json = Column(Text, nullable=False, default="[]")
    quarantined_spans_json = Column(Text, nullable=False, default="[]")
    has_injection = Column(Boolean, nullable=False, default=False)
    keyword_stuffed = Column(Boolean, nullable=False, default=False)
    stuffing_score = Column(Float, nullable=False, default=0.0)
    extractor_used = Column(String(64), nullable=False, default="pymupdf")
    name = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(64), nullable=True)
    location = Column(String(255), nullable=True)
    summary = Column(Text, nullable=True)
    education_json = Column(Text, nullable=False, default="[]")
    jobs_json = Column(Text, nullable=False, default="[]")
    years_experience = Column(Float, nullable=False, default=0.0)
    skills_listed_json = Column(Text, nullable=False, default="[]")
    skills_evidenced_json = Column(Text, nullable=False, default="[]")
    skills_all_json = Column(Text, nullable=False, default="[]")
    skill_spans_json = Column(Text, nullable=False, default="[]")
    pii_detected_json = Column(Text, nullable=False, default="{}")
    ingest_status = Column(String(32), nullable=False, default="completed")
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class RankingRun(Base):
    __tablename__ = "ranking_runs"

    id = Column(String(64), primary_key=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="PLANNED")
    current_state = Column(String(32), nullable=False, default="PLANNED")
    iteration_count = Column(Integer, nullable=False, default=0)
    max_iterations = Column(Integer, nullable=False, default=2)
    max_wall_time_s = Column(Float, nullable=False, default=30.0)
    max_tokens = Column(Integer, nullable=False, default=50000)
    tokens_used = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
    idempotency_key = Column(String(128), nullable=True, unique=True)
    blind_mode = Column(Boolean, nullable=False, default=False)
    index_version = Column(String(64), nullable=False, default="hybrid-v1.0.0")
    scoring_config_version = Column(String(64), nullable=False, default="scoring-v1.0.0")
    model_ids_used_json = Column(Text, nullable=False, default="[]")
    checkpoint_json = Column(Text, nullable=False, default="{}")
    error_message = Column(Text, nullable=True)
    created_by = Column(String(120), nullable=False, default="system")
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RankedCandidate(Base):
    __tablename__ = "ranked_candidates"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("ranking_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(String(64), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    rank = Column(Integer, nullable=False)
    overall_score = Column(Float, nullable=False)
    subscores_json = Column(Text, nullable=False)
    must_have_gaps_json = Column(Text, nullable=False, default="[]")
    flags_json = Column(Text, nullable=False, default="{}")
    decision_status = Column(String(32), nullable=False, default="shortlisted")
    explanation_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentTrace(Base):
    __tablename__ = "agent_traces"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("ranking_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    step_index = Column(Integer, nullable=False)
    state = Column(String(32), nullable=False)
    agent_name = Column(String(64), nullable=False)
    input_hash = Column(String(64), nullable=False)
    output_summary_json = Column(Text, nullable=False, default="{}")
    tool_calls_json = Column(Text, nullable=False, default="[]")
    model_ids_json = Column(Text, nullable=False, default="[]")
    latency_ms = Column(Float, nullable=False, default=0.0)
    tokens = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("ranking_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    resume_id = Column(String(64), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False)
    candidate_name = Column(String(255), nullable=False)
    proposed_action = Column(String(32), nullable=False, default="reject")  # reject|offer
    status = Column(String(32), nullable=False, default="pending_approval")  # pending_approval|approved|overridden
    reason = Column(Text, nullable=False, default="")
    proposed_by = Column(String(120), nullable=False)
    decided_by = Column(String(120), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    seq = Column(Integer, primary_key=True, autoincrement=True)
    id = Column(String(64), unique=True, nullable=False)
    actor = Column(String(120), nullable=False)
    actor_role = Column(String(32), nullable=False)
    action = Column(String(64), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=False)
    reason = Column(Text, nullable=False, default="")
    model_ids_json = Column(Text, nullable=False, default="[]")
    before_state_json = Column(Text, nullable=True)
    after_state_json = Column(Text, nullable=True)
    prev_hash = Column(String(64), nullable=False)
    entry_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelInvocation(Base):
    __tablename__ = "model_invocations"

    id = Column(String(64), primary_key=True)
    model_id = Column(String(128), nullable=False, index=True)
    task = Column(String(64), nullable=False)
    latency_ms = Column(Float, nullable=False)
    tokens = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="ok")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class CandidatePipeline(Base):
    __tablename__ = "candidate_pipelines"

    id = Column(String(64), primary_key=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(String(64), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id = Column(String(64), nullable=True)
    stage = Column(String(32), nullable=False, default="screened")  # applied|screened|technical_interview|final_interview|offer|hired|rejected_approved
    notes = Column(Text, nullable=False, default="")
    owner = Column(String(120), nullable=False, default="recruiter")
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class InterviewFeedback(Base):
    __tablename__ = "interview_feedbacks"

    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), ForeignKey("ranking_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(String(64), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    interviewer = Column(String(120), nullable=False)
    overall_rating = Column(Integer, nullable=False)  # 1..5
    recommendation = Column(String(32), nullable=False, default="yes")  # strong_yes|yes|mixed|no
    question_scores_json = Column(Text, nullable=False, default="[]")
    notes = Column(Text, nullable=False, default="")
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"

    id = Column(String(64), primary_key=True)
    job_id = Column(String(64), nullable=True, index=True)
    resume_id = Column(String(64), nullable=True, index=True)
    run_id = Column(String(64), nullable=True)
    recipient_email = Column(String(255), nullable=False)
    recipient_name = Column(String(255), nullable=False)
    subject = Column(String(500), nullable=False)
    body = Column(Text, nullable=False)
    category = Column(String(32), nullable=False, default="outreach")  # outreach|feedback|approval_alert
    status = Column(String(32), nullable=False, default="queued_for_approval")  # queued_for_approval|dispatched
    delivery_channel = Column(String(64), nullable=True)
    webhook_notified = Column(Boolean, nullable=False, default=False)
    created_by = Column(String(120), nullable=False)
    approved_by = Column(String(120), nullable=True)
    org_id = Column(String(64), nullable=False, default="default-org")
    dispatched_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class HumanQrel(Base):
    __tablename__ = "human_qrels"

    id = Column(String(64), primary_key=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(String(64), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(Integer, nullable=False)  # 0=poor, 1=partial, 2=strong, 3=ideal
    note = Column(Text, nullable=False, default="")
    rated_by = Column(String(120), nullable=False)
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class FairnessAuditRecord(Base):
    __tablename__ = "fairness_audits"

    id = Column(String(64), primary_key=True)
    job_id = Column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    spearman_rho = Column(Float, nullable=False)
    kendall_tau = Column(Float, nullable=False)
    top10_overlap = Column(Float, nullable=False)
    max_rank_shift = Column(Integer, nullable=False, default=0)
    flagged_shifts_json = Column(Text, nullable=False, default="[]")
    status = Column(String(32), nullable=False, default="pass")  # pass|review_recommended
    summary = Column(Text, nullable=False, default="")
    audited_by = Column(String(120), nullable=False)
    org_id = Column(String(64), nullable=False, default="default-org")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
