from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.db.models import Approval, RankedCandidate, Resume, User


def propose_adverse_action(
    db: Session,
    *,
    run_id: str,
    job_id: str,
    resume_id: str,
    proposed_action: str,
    reason: str,
    proposer: User,
) -> Approval:
    if proposed_action not in ("reject", "offer"):
        raise HTTPException(status_code=400, detail="proposed_action must be 'reject' or 'offer'")
    if not reason.strip():
        raise HTTPException(status_code=400, detail="A non-empty reason is required for consequential actions")

    rc = db.execute(
        select(RankedCandidate).where(
            RankedCandidate.run_id == run_id,
            RankedCandidate.resume_id == resume_id,
        )
    ).scalar_one_or_none()
    if not rc:
        raise HTTPException(status_code=404, detail="Ranked candidate not found in this run")

    resume = db.execute(select(Resume).where(Resume.id == resume_id)).scalar_one_or_none()
    cand_name = (resume.name if resume and resume.name else None) or resume_id

    existing = db.execute(
        select(Approval).where(
            Approval.run_id == run_id,
            Approval.resume_id == resume_id,
            Approval.status == "pending_approval",
        )
    ).scalar_one_or_none()
    if existing:
        return existing

    prev_status = rc.decision_status
    rc.decision_status = "pending_approval"

    approval = Approval(
        id=f"apr_{uuid.uuid4().hex[:14]}",
        run_id=run_id,
        job_id=job_id,
        resume_id=resume_id,
        candidate_name=cand_name,
        proposed_action=proposed_action,
        status="pending_approval",
        reason=reason.strip(),
        proposed_by=proposer.username,
        org_id=proposer.org_id,
    )
    db.add(approval)
    db.flush()

    record_audit_event(
        db,
        actor=proposer.username,
        actor_role=proposer.role,
        action=f"propose_{proposed_action}",
        resource_type="approval",
        resource_id=approval.id,
        reason=reason.strip(),
        before_state={"decision_status": prev_status},
        after_state={"decision_status": "pending_approval", "approval_status": "pending_approval"},
    )
    db.commit()
    db.refresh(approval)
    return approval


def decide_approval(
    db: Session,
    *,
    approval_id: str,
    decision: str,  # "approved" | "overridden"
    reason: str,
    approver: User,
) -> Approval:
    if approver.role not in ("approver", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only users with 'approver' or 'admin' role may decide consequential actions",
        )
    if decision not in ("approved", "overridden"):
        raise HTTPException(status_code=400, detail="decision must be 'approved' or 'overridden'")
    if not reason.strip():
        raise HTTPException(status_code=400, detail="A mandatory reason is required to approve or override")

    approval = db.execute(select(Approval).where(Approval.id == approval_id)).scalar_one_or_none()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval record not found")
    if approval.status != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Approval already decided ({approval.status})")

    rc = db.execute(
        select(RankedCandidate).where(
            RankedCandidate.run_id == approval.run_id,
            RankedCandidate.resume_id == approval.resume_id,
        )
    ).scalar_one_or_none()

    prev_rc_status = rc.decision_status if rc else None
    new_rc_status = (
        f"approved_{approval.proposed_action}" if decision == "approved" else "overridden"
    )
    if rc:
        rc.decision_status = new_rc_status

    approval.status = decision
    approval.reason = f"{approval.reason} | Decision ({approver.username}): {reason.strip()}"
    approval.decided_by = approver.username
    approval.decided_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        actor=approver.username,
        actor_role=approver.role,
        action=f"approval_{decision}",
        resource_type="approval",
        resource_id=approval.id,
        reason=reason.strip(),
        before_state={"decision_status": prev_rc_status, "approval_status": "pending_approval"},
        after_state={"decision_status": new_rc_status, "approval_status": decision},
    )
    db.commit()
    db.refresh(approval)
    return approval


def guard_no_direct_adverse_status(db: Session, run_id: str, resume_id: str, target_status: str) -> None:
    """Structural guard preventing any non-approved path from setting rejected/offered status."""
    if target_status in ("rejected", "approved_reject", "offered", "approved_offer"):
        approved = db.execute(
            select(Approval).where(
                Approval.run_id == run_id,
                Approval.resume_id == resume_id,
                Approval.status == "approved",
            )
        ).scalar_one_or_none()
        if not approved:
            raise PermissionError(
                f"Blocked adverse status '{target_status}' for {resume_id}: no human approval record exists."
            )
