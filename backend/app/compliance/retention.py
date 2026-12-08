from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.compliance.erasure import erase_candidate
from backend.app.core.config import get_settings
from backend.app.db.models import CandidatePipeline, Resume


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def build_retention_report(
    db: Session,
    *,
    org_id: str = "default-org",
    retention_days: int | None = None,
) -> dict[str, Any]:
    """Inspect all stored resumes against configurable retention SLA without mutating data."""
    days = retention_days if retention_days is not None else get_settings().retention_days
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    resumes = db.execute(select(Resume).where(Resume.org_id == org_id).order_by(Resume.created_at.asc())).scalars().all()
    hired_ids = set(
        db.execute(
            select(CandidatePipeline.resume_id).where(
                CandidatePipeline.org_id == org_id,
                CandidatePipeline.stage == "hired",
            )
        ).scalars().all()
    )

    expired_candidates: list[dict[str, Any]] = []
    protected_hired = 0
    for r in resumes:
        created = _ensure_utc(r.created_at)
        age_days = max(0, (now - created).days)
        if created <= cutoff:
            if r.id in hired_ids:
                protected_hired += 1
                continue
            expired_candidates.append(
                {
                    "resume_id": r.id,
                    "filename": r.filename,
                    "created_at": created.isoformat(),
                    "age_days": age_days,
                }
            )

    return {
        "policy_retention_days": days,
        "cutoff_iso": cutoff.isoformat(),
        "total_resumes": len(resumes),
        "expired_eligible_count": len(expired_candidates),
        "protected_hired_count": protected_hired,
        "expired_candidates": expired_candidates,
    }


def execute_retention_purge(
    db: Session,
    *,
    org_id: str,
    actor: str,
    actor_role: str,
    retention_days: int | None = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    """
    Purge expired non-hired resumes across all stores via erase_candidate().
    When dry_run=True, returns exact report without mutating storage.
    """
    report = build_retention_report(db, org_id=org_id, retention_days=retention_days)
    purged_ids: list[str] = []

    if not dry_run:
        for item in report["expired_candidates"]:
            erase_candidate(
                db,
                resume_id=item["resume_id"],
                actor=actor,
                actor_role=actor_role,
                reason=f"Automated retention policy purge (> {report['policy_retention_days']} days)",
            )
            purged_ids.append(item["resume_id"])

        record_audit_event(
            db,
            actor=actor,
            actor_role=actor_role,
            action="retention_purge_executed",
            resource_type="privacy_retention",
            resource_id=org_id,
            reason=f"Purged {len(purged_ids)} expired resume(s) older than {report['policy_retention_days']} days",
            after_state={"purged_count": len(purged_ids), "purged_ids": purged_ids},
        )
        db.commit()

    return {
        "dry_run": dry_run,
        "purged_count": len(purged_ids),
        "purged_ids": purged_ids,
        "report": report,
    }
