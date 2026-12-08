from __future__ import annotations

import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.core.config import get_settings
from backend.app.db.models import EmailOutbox, User


def emit_webhook_event(event_type: str, payload: dict[str, Any]) -> bool:
    """Best-effort webhook notification (Slack/Teams/generic). Never fails caller if offline."""
    settings = get_settings()
    if not settings.webhook_url:
        return False
    try:
        resp = httpx.post(
            settings.webhook_url,
            json={"event": event_type, "timestamp": datetime.now(timezone.utc).isoformat(), "payload": payload},
            timeout=2.0,
        )
        return resp.status_code < 400
    except Exception:
        return False


def queue_outbox_email(
    db: Session,
    *,
    job_id: str | None,
    resume_id: str | None,
    run_id: str | None,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body: str,
    category: str,
    created_by: User | str,
    org_id: str | None = None,
) -> EmailOutbox:
    actor_name = created_by if isinstance(created_by, str) else created_by.username
    actor_role = "public" if isinstance(created_by, str) else created_by.role
    resolved_org = org_id or ("default-org" if isinstance(created_by, str) else created_by.org_id)
    msg = EmailOutbox(
        id=f"msg_{uuid.uuid4().hex[:14]}",
        job_id=job_id,
        resume_id=resume_id,
        run_id=run_id,
        recipient_email=recipient_email or "[MASKED]",
        recipient_name=recipient_name or "Candidate",
        subject=subject.strip(),
        body=body.strip(),
        category=category,
        status="queued_for_approval",
        created_by=actor_name,
        org_id=resolved_org,
    )
    db.add(msg)
    record_audit_event(
        db,
        actor=actor_name,
        actor_role=actor_role,
        action="outbox_queued",
        resource_type="email_outbox",
        resource_id=msg.id,
        after_state={"category": category, "resume_id": resume_id, "subject": msg.subject},
    )
    db.commit()
    db.refresh(msg)
    return msg


def dispatch_outbox_email(db: Session, *, msg_id: str, dispatcher: User) -> EmailOutbox:
    if dispatcher.role not in ("recruiter", "approver", "admin"):
        raise HTTPException(status_code=403, detail="Role not authorized to dispatch candidate communications")
    msg = db.execute(
        select(EmailOutbox).where(EmailOutbox.id == msg_id, EmailOutbox.org_id == dispatcher.org_id)
    ).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Outbox message not found")
    if msg.status == "dispatched":
        return msg

    settings = get_settings()
    delivery_channel = "local_outbox_preview"
    if settings.smtp_host and "@" in (msg.recipient_email or "") and not msg.recipient_email.startswith("["):
        try:
            email_obj = EmailMessage()
            email_obj["From"] = settings.smtp_from
            email_obj["To"] = msg.recipient_email
            email_obj["Subject"] = msg.subject
            email_obj.set_content(msg.body)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5.0) as server:
                if settings.smtp_user and settings.smtp_password:
                    server.starttls()
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(email_obj)
            delivery_channel = "smtp"
        except Exception:
            delivery_channel = "local_outbox_fallback"

    wh_sent = emit_webhook_event(
        "email_dispatched",
        {"msg_id": msg.id, "category": msg.category, "resume_id": msg.resume_id, "channel": delivery_channel},
    )

    msg.status = "dispatched"
    msg.delivery_channel = delivery_channel
    msg.webhook_notified = wh_sent
    msg.approved_by = dispatcher.username
    msg.dispatched_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        actor=dispatcher.username,
        actor_role=dispatcher.role,
        action="outbox_dispatched",
        resource_type="email_outbox",
        resource_id=msg.id,
        after_state={"channel": delivery_channel, "webhook_notified": wh_sent, "resume_id": msg.resume_id},
    )
    db.commit()
    db.refresh(msg)
    return msg


def serialize_outbox(m: EmailOutbox) -> dict[str, Any]:
    return {
        "id": m.id,
        "job_id": m.job_id,
        "resume_id": m.resume_id,
        "run_id": m.run_id,
        "recipient_email": m.recipient_email,
        "recipient_name": m.recipient_name,
        "subject": m.subject,
        "body": m.body,
        "category": m.category,
        "status": m.status,
        "delivery_channel": m.delivery_channel,
        "webhook_notified": m.webhook_notified,
        "created_by": m.created_by,
        "approved_by": m.approved_by,
        "dispatched_at": m.dispatched_at.isoformat() if m.dispatched_at else None,
        "created_at": m.created_at.isoformat(),
    }
