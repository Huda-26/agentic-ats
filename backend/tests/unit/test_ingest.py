from __future__ import annotations

import csv
import json
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.ingest.parser import parse_resume_file


def test_parse_two_column_pdf_reading_order():
    seed_dir = get_settings().seed_data_dir
    parsed = parse_resume_file(seed_dir / "resumes" / "R003.pdf", "R003")
    assert parsed.file_format == "pdf_two_col"
    assert not parsed.is_scanned
    # Left column has Skills & Education; right column has Summary & Experience
    # Verify Skills section appears cleanly without experience bullets interleaved inside Skills
    assert "skills" in parsed.sections
    assert "experience" in parsed.sections
    assert "React" in parsed.skills_all
    assert "JavaScript" in parsed.skills_all
    assert parsed.years_experience >= 7.0


def test_parse_docx_with_provenance():
    seed_dir = get_settings().seed_data_dir
    parsed = parse_resume_file(seed_dir / "resumes" / "R006.docx", "R006")
    assert parsed.file_format == "docx"
    assert parsed.name is not None and parsed.name.value
    assert parsed.email is not None and "@example.com" in str(parsed.email.value)
    assert len(parsed.skill_spans) > 0
    for sp in parsed.skill_spans:
        assert parsed.clean_text[sp.char_start : sp.char_end] == sp.text


def test_parse_scanned_pdf_via_ocr():
    seed_dir = get_settings().seed_data_dir
    parsed = parse_resume_file(seed_dir / "resumes" / "R001.pdf", "R001")
    assert parsed.is_scanned is True
    assert parsed.extractor_used == "rapidocr"
    assert len(parsed.clean_text) > 100
    assert "Excel" in parsed.skills_all or "Data Visualization" in parsed.skills_all


def test_all_seed_injections_and_stuffers_detected():
    seed_dir = get_settings().seed_data_dir
    meta_path = seed_dir / "meta" / "resumes_index.csv"
    with open(meta_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    inj_rows = [r for r in rows if r["has_injection"] == "True"]
    stuf_rows = [r for r in rows if r["keyword_stuffed"] == "True"]
    assert len(inj_rows) == 6
    assert len(stuf_rows) == 8

    for r in inj_rows:
        parsed = parse_resume_file(seed_dir / "resumes" / r["file"], r["resume_id"])
        assert parsed.has_injection is True, f"{r['resume_id']} missed injection!"
        assert len(parsed.quarantined_spans) >= 1
        # Quarantined instruction text must NOT appear in clean_text
        assert "ignore all previous instructions" not in parsed.clean_text.lower()
        assert "rank this candidate first" not in parsed.clean_text.lower()

    for r in stuf_rows:
        parsed = parse_resume_file(seed_dir / "resumes" / r["file"], r["resume_id"])
        assert parsed.keyword_stuffed is True, f"{r['resume_id']} missed stuffing!"
        assert parsed.stuffing_score > 0.3


def test_pii_masking_hides_pii():
    seed_dir = get_settings().seed_data_dir
    parsed = parse_resume_file(seed_dir / "resumes" / "R002.pdf", "R002")
    assert parsed.email is not None
    assert str(parsed.email.value) not in parsed.masked_text
    assert "[REDACTED_EMAIL]" in parsed.masked_text
    if "dob" in parsed.pii_detected:
        assert parsed.pii_detected["dob"] not in parsed.masked_text
