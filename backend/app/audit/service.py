from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import AuditLog


GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    *,
    entry_id: str,
    actor: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    reason: str,
    model_ids_json: str,
    before_state_json: str | None,
    after_state_json: str | None,
    prev_hash: str,
    created_at_iso: str,
) -> str:
    payload = json.dumps(
        {
            "id": entry_id,
            "actor": actor,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "reason": reason,
            "model_ids_json": model_ids_json,
            "before_state_json": before_state_json,
            "after_state_json": after_state_json,
            "prev_hash": prev_hash,
            "created_at": created_at_iso,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    *,
    actor: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    reason: str = "",
    model_ids: list[str] | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
) -> AuditLog:
    last_row = db.execute(select(AuditLog).order_by(AuditLog.seq.desc()).limit(1)).scalar_one_or_none()
    prev_hash = last_row.entry_hash if last_row else GENESIS_HASH

    entry_id = f"aud_{uuid.uuid4().hex[:16]}"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    now_iso = now.isoformat()
    m_json = json.dumps(model_ids or [], sort_keys=True)
    b_json = json.dumps(before_state, sort_keys=True) if before_state is not None else None
    a_json = json.dumps(after_state, sort_keys=True) if after_state is not None else None

    entry_hash = _compute_entry_hash(
        entry_id=entry_id,
        actor=actor,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        reason=reason,
        model_ids_json=m_json,
        before_state_json=b_json,
        after_state_json=a_json,
        prev_hash=prev_hash,
        created_at_iso=now_iso,
    )

    row = AuditLog(
        id=entry_id,
        actor=actor,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        reason=reason,
        model_ids_json=m_json,
        before_state_json=b_json,
        after_state_json=a_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
        created_at=now,
    )
    db.add(row)
    db.flush()
    return row


def verify_audit_chain(db: Session) -> dict[str, Any]:
    rows = db.execute(select(AuditLog).order_by(AuditLog.seq.asc())).scalars().all()
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_entries": len(rows),
                "broken_at_seq": row.seq,
                "broken_at_id": row.id,
                "reason": "prev_hash mismatch",
            }
        ca = row.created_at
        if ca.tzinfo is None:
            ca = ca.replace(tzinfo=timezone.utc)
        recomputed = _compute_entry_hash(
            entry_id=row.id,
            actor=row.actor,
            actor_role=row.actor_role,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            reason=row.reason,
            model_ids_json=row.model_ids_json,
            before_state_json=row.before_state_json,
            after_state_json=row.after_state_json,
            prev_hash=row.prev_hash,
            created_at_iso=ca.replace(microsecond=0).isoformat(),
        )
        if recomputed != row.entry_hash:
            return {
                "valid": False,
                "checked_entries": len(rows),
                "broken_at_seq": row.seq,
                "broken_at_id": row.id,
                "reason": "entry_hash mismatch (row tampered)",
            }
        expected_prev = row.entry_hash

    return {
        "valid": True,
        "checked_entries": len(rows),
        "broken_at_seq": None,
        "broken_at_id": None,
        "head_hash": expected_prev,
    }
