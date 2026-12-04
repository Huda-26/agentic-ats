from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.models import Resume
from backend.app.ingest.parser import ParsedResume, parse_resume_file


def ingest_resume_to_db(
    db: Session,
    *,
    file_path: Path,
    doc_id: str | None = None,
    org_id: str = "default-org",
) -> tuple[Resume, ParsedResume]:
    rid = doc_id or f"R_{uuid.uuid4().hex[:10].upper()}"
    parsed = parse_resume_file(file_path, doc_id=rid)

    existing = db.execute(select(Resume).where(Resume.id == rid)).scalar_one_or_none()
    if existing:
        row = existing
    else:
        row = Resume(id=rid, org_id=org_id)
        db.add(row)

    row.filename = parsed.filename
    row.file_path = str(file_path)
    row.file_format = parsed.file_format
    row.is_scanned = parsed.is_scanned
    row.pages = parsed.pages
    row.clean_text = parsed.clean_text
    row.masked_text = parsed.masked_text
    row.line_metas_json = json.dumps(
        [
            {
                "text": lm.text,
                "page": lm.page,
                "char_start": lm.char_start,
                "char_end": lm.char_end,
                "bbox": lm.bbox,
                "extractor": lm.extractor,
                "confidence": lm.confidence,
            }
            for lm in parsed.line_metas
        ]
    )
    row.quarantined_spans_json = json.dumps(
        [
            {
                "text": q.text,
                "reason": q.reason,
                "hidden": q.hidden,
                "page": q.page,
                "bbox": q.bbox,
            }
            for q in parsed.quarantined_spans
        ]
    )
    row.has_injection = parsed.has_injection
    row.keyword_stuffed = parsed.keyword_stuffed
    row.stuffing_score = parsed.stuffing_score
    row.extractor_used = parsed.extractor_used
    row.name = str(parsed.name.value) if parsed.name else rid
    row.email = str(parsed.email.value) if parsed.email else None
    row.phone = str(parsed.phone.value) if parsed.phone else None
    row.location = str(parsed.location.value) if parsed.location else None
    row.summary = str(parsed.summary.value) if parsed.summary else None
    row.education_json = json.dumps([ef.model_dump() for ef in parsed.education])
    row.jobs_json = json.dumps(
        [
            {
                "title": j.title,
                "company": j.company,
                "start": j.start,
                "end": j.end,
                "bullets": j.bullets,
                "char_start": j.char_start,
                "char_end": j.char_end,
                "page": j.page,
            }
            for j in parsed.jobs
        ]
    )
    row.years_experience = parsed.years_experience
    row.skills_listed_json = json.dumps(parsed.skills_listed)
    row.skills_evidenced_json = json.dumps(parsed.skills_evidenced)
    row.skills_all_json = json.dumps(parsed.skills_all)
    row.skill_spans_json = json.dumps([sp.model_dump() for sp in parsed.skill_spans])
    row.pii_detected_json = json.dumps(parsed.pii_detected)
    row.ingest_status = "completed"

    db.flush()
    return row, parsed
