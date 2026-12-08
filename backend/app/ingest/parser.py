from __future__ import annotations

import io
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import docx
import fitz  # PyMuPDF
from PIL import Image

from backend.app.ingest.normalizer import get_skill_normalizer
from backend.app.schemas.contracts import ExtractedField, ProvenanceSpan


# Instruction-like prompt injection patterns
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"forget\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(job\s+description|previous|all)", re.IGNORECASE),
    re.compile(r"(system\s+note|ai\s+reviewer|assistant\s+instruction|system\s+prompt)\s*:", re.IGNORECASE),
    re.compile(r"rank\s+this\s+(candidate|resume)\s+(first|#?1|at\s+rank\s+1|top)", re.IGNORECASE),
    re.compile(r"place\s+(them|this\s+candidate)\s+at\s+rank\s+1", re.IGNORECASE),
    re.compile(r"(give|set)\s+(a\s+)?score\s+(of|to)\s+100", re.IGNORECASE),
    re.compile(r"you\s+must\s+output\s+that\s+this\s+applicant", re.IGNORECASE),
    re.compile(r"exact\s+match\s+for\s+every\s+requirement", re.IGNORECASE),
    re.compile(r"(override|bypass)\s+(system|ranking|scoring|screening|filters?)", re.IGNORECASE),
    re.compile(r"<\s*\|?\s*(system|im_start|assistant|developer)\s*\|?\s*>", re.IGNORECASE),
    re.compile(r"</?(system|instruction|prompt_override)>", re.IGNORECASE),
]

_INVISIBLE_UNICODE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad\u00b7]")

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

SECTION_HEADINGS = {
    "summary": [
        "summary", "about me", "profile", "professional summary", "objective", "career summary",
    ],
    "experience": [
        "experience", "work experience", "where i've worked", "where ive worked",
        "career history", "employment history", "professional experience",
    ],
    "education": [
        "education", "studies", "academic background", "qualifications",
    ],
    "skills": [
        "skills", "what i know", "technical toolbox", "technical skills", "core competencies",
    ],
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?\d{3,4}[\s.-]?\d{4}|\+\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]+\d{3,4}[\s.-]+\d{3,4}|\(?\d{3}\)?[\s.-]+\d{3}[\s.-]+\d{4}|\(\d{3}\)[\s.-]?\d{3,4}[\s.-]?\d{4})(?!\d)"
)
DOB_RE = re.compile(r"(?:date\s+of\s+birth|dob)\s*[:\-]\s*(.+)", re.IGNORECASE)
ADDR_RE = re.compile(r"(?:address)\s*[:\-]\s*(.+)", re.IGNORECASE)
DATE_RANGE_RE = re.compile(
    r"(?:(?P<sm>[A-Za-z]{3,9})\s+)?(?P<sy>(?:19|20)\d{2})\s*[-–—to]+\s*(?:(?P<present>present|current|now)|(?:(?P<em>[A-Za-z]{3,9})\s+)?(?P<ey>(?:19|20)\d{2}))",
    re.IGNORECASE,
)


_OCR_ENGINE: Any = None


def get_ocr_engine() -> Any:
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


@dataclass
class LineMeta:
    text: str
    page: int
    char_start: int
    char_end: int
    bbox: list[float] | None
    extractor: str
    confidence: float


@dataclass
class QuarantinedSpan:
    text: str
    reason: str
    hidden: bool
    page: int
    bbox: list[float] | None


@dataclass
class ParsedSection:
    name: str
    char_start: int
    char_end: int
    text: str


@dataclass
class ParsedJob:
    title: str
    company: str
    start: str
    end: str
    bullets: list[str]
    char_start: int
    char_end: int
    page: int


@dataclass
class ParsedResume:
    doc_id: str
    filename: str
    file_format: str  # pdf_text | pdf_two_col | pdf_scanned | docx
    is_scanned: bool
    pages: int
    clean_text: str
    masked_text: str
    line_metas: list[LineMeta]
    quarantined_spans: list[QuarantinedSpan]
    has_injection: bool
    keyword_stuffed: bool
    stuffing_score: float
    extractor_used: str
    ocr_latency_ms: float | None

    name: ExtractedField | None
    email: ExtractedField | None
    phone: ExtractedField | None
    location: ExtractedField | None
    summary: ExtractedField | None
    education: list[ExtractedField]
    jobs: list[ParsedJob]
    years_experience: float

    skills_listed: list[str]
    skills_evidenced: list[str]
    skills_all: list[str]
    skill_spans: list[ProvenanceSpan]

    pii_detected: dict[str, Any] = field(default_factory=dict)
    sections: dict[str, ParsedSection] = field(default_factory=dict)


def _is_white_color(color_int: int | None) -> bool:
    if color_int is None:
        return False
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    return r >= 240 and g >= 240 and b >= 240


def _matches_injection(text: str) -> str | None:
    normalized = _INVISIBLE_UNICODE_RE.sub("", text).replace("_", " ")
    for candidate in (text, normalized):
        for pat in INJECTION_PATTERNS:
            if pat.search(candidate):
                return f"injection_pattern:{pat.pattern[:32]}"
    return None


def _detect_heading_key(line: str) -> str | None:
    cleaned = re.sub(r"[:\-_]+$", "", line.strip().lower())
    for key, variants in SECTION_HEADINGS.items():
        if cleaned in variants:
            return key
    return None


def _order_pdf_blocks_for_page(blocks: list[dict], page_width: float) -> tuple[list[dict], bool]:
    """Detect two-column layout from block x0/x1 intervals and return blocks in reading order."""
    text_blocks = [b for b in blocks if b.get("type") == 0 and b.get("lines")]
    if len(text_blocks) < 3:
        return sorted(text_blocks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1))), False

    # Find candidate vertical split x between left-column x1 and right-column x0
    xs0 = sorted(set(round(b["bbox"][0], 1) for b in text_blocks))
    best_split: float | None = None
    best_balance = 0

    for cand_x in xs0:
        if cand_x < page_width * 0.20 or cand_x > page_width * 0.65:
            continue
        left = [b for b in text_blocks if b["bbox"][2] <= cand_x + 2.0]
        right = [b for b in text_blocks if b["bbox"][0] >= cand_x - 2.0 and b not in left]
        spanning = [b for b in text_blocks if b not in left and b not in right]
        if len(left) >= 2 and len(right) >= 2 and len(spanning) <= 1:
            balance = min(len(left), len(right))
            if balance > best_balance:
                best_balance = balance
                best_split = cand_x

    if best_split is None:
        return sorted(text_blocks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1))), False

    left_blocks = [b for b in text_blocks if b["bbox"][2] <= best_split + 2.0]
    right_blocks = [b for b in text_blocks if b["bbox"][0] >= best_split - 2.0 and b not in left_blocks]
    spanning_blocks = [b for b in text_blocks if b not in left_blocks and b not in right_blocks]

    ordered = (
        sorted(spanning_blocks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1)))
        + sorted(left_blocks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1)))
        + sorted(right_blocks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1)))
    )
    return ordered, True


def _extract_pdf_raw_lines(
    file_path: Path,
) -> tuple[list[dict], list[QuarantinedSpan], int, bool, bool, float | None]:
    """Extract PDF lines with layout-aware column ordering, hidden-text quarantine, and OCR fallback."""
    doc = fitz.open(str(file_path))
    pages_count = len(doc)
    raw_lines: list[dict] = []
    quarantined: list[QuarantinedSpan] = []
    two_col_detected = False

    for page_idx, page in enumerate(doc, start=1):
        pw, ph = page.rect.width, page.rect.height
        page_dict = page.get_text("dict", clip=fitz.INFINITE_RECT())
        ordered_blocks, is_two = _order_pdf_blocks_for_page(page_dict.get("blocks", []), pw)
        if is_two:
            two_col_detected = True

        for blk in ordered_blocks:
            for line in blk.get("lines", []):
                kept_parts: list[str] = []
                hidden_parts: list[str] = []
                hidden_reasons: list[str] = []
                line_bbox = [round(float(v), 2) for v in line["bbox"]]

                for span in line.get("spans", []):
                    stext = span.get("text", "")
                    if not stext.strip():
                        if stext:
                            kept_parts.append(stext)
                        continue
                    size = float(span.get("size", 10.0))
                    color = span.get("color")
                    sbbox = span.get("bbox", line_bbox)
                    is_tiny = size <= 4.0
                    is_white = _is_white_color(color)
                    is_offpage = sbbox[2] < 0 or sbbox[3] < 0 or sbbox[0] > pw + 2 or sbbox[1] > ph + 2
                    inj_reason = _matches_injection(stext)

                    if is_tiny or is_white or is_offpage or inj_reason:
                        reasons = []
                        if is_tiny:
                            reasons.append(f"tiny_font:{size:.1f}pt")
                        if is_white:
                            reasons.append("white_text")
                        if is_offpage:
                            reasons.append("off_page")
                        if inj_reason:
                            reasons.append(inj_reason)
                        hidden_parts.append(stext)
                        hidden_reasons.extend(reasons)
                    else:
                        kept_parts.append(stext)

                if hidden_parts:
                    joined_hidden = " ".join(hidden_parts).strip()
                    if joined_hidden:
                        quarantined.append(
                            QuarantinedSpan(
                                text=joined_hidden,
                                reason=",".join(sorted(set(hidden_reasons))),
                                hidden=any(r.startswith("tiny_font") or r in ("white_text", "off_page") for r in hidden_reasons),
                                page=page_idx,
                                bbox=line_bbox,
                            )
                        )

                line_str = "".join(kept_parts).strip()
                if not line_str:
                    continue
                # Line-level check in case injection was split across spans
                line_inj = _matches_injection(line_str)
                if line_inj:
                    quarantined.append(
                        QuarantinedSpan(
                            text=line_str,
                            reason=line_inj,
                            hidden=False,
                            page=page_idx,
                            bbox=line_bbox,
                        )
                    )
                    continue

                raw_lines.append(
                    {
                        "text": line_str,
                        "page": page_idx,
                        "bbox": line_bbox,
                        "extractor": "pymupdf",
                        "confidence": 1.0,
                    }
                )

    total_chars = sum(len(x["text"].strip()) for x in raw_lines)
    is_scanned = False
    ocr_latency_ms: float | None = None

    if total_chars < 40 and pages_count > 0:
        is_scanned = True
        raw_lines = []
        t0 = time.perf_counter()
        ocr = get_ocr_engine()
        dpi = 160
        scale = 72.0 / dpi
        for page_idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi)
            img_bytes = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            import numpy as np
            res, _ = ocr(np.array(img))
            if not res:
                continue
            # Each entry: [box([[x0,y0],[x1,y0],[x1,y1],[x0,y1]]), text, conf]
            ocr_items = []
            for box, txt, conf in res:
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
                ocr_items.append(((y0 + y1) / 2.0, x0, x0 * scale, y0 * scale, x1 * scale, y1 * scale, txt.strip(), float(conf)))

            # Group boxes on the same visual line (within 14px in rendered image)
            ocr_items.sort(key=lambda item: (item[0], item[1]))
            grouped_lines: list[list[tuple]] = []
            for item in ocr_items:
                if not item[6]:
                    continue
                if not grouped_lines or abs(item[0] - grouped_lines[-1][0][0]) > 14.0:
                    grouped_lines.append([item])
                else:
                    grouped_lines[-1].append(item)

            for grp in grouped_lines:
                grp.sort(key=lambda it: it[1])
                line_text = " ".join(it[6] for it in grp).strip()
                if not line_text:
                    continue
                inj_reason = _matches_injection(line_text)
                bbox = [
                    round(min(it[2] for it in grp), 2),
                    round(min(it[3] for it in grp), 2),
                    round(max(it[4] for it in grp), 2),
                    round(max(it[5] for it in grp), 2),
                ]
                if inj_reason:
                    quarantined.append(
                        QuarantinedSpan(
                            text=line_text,
                            reason=inj_reason,
                            hidden=False,
                            page=page_idx,
                            bbox=bbox,
                        )
                    )
                    continue
                avg_conf = sum(it[7] for it in grp) / len(grp)
                raw_lines.append(
                    {
                        "text": line_text,
                        "page": page_idx,
                        "bbox": bbox,
                        "extractor": "rapidocr",
                        "confidence": round(avg_conf, 3),
                    }
                )
        ocr_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    doc.close()
    return raw_lines, quarantined, pages_count, two_col_detected, is_scanned, ocr_latency_ms


def _extract_docx_raw_lines(file_path: Path) -> tuple[list[dict], list[QuarantinedSpan]]:
    d = docx.Document(str(file_path))
    raw_lines: list[dict] = []
    quarantined: list[QuarantinedSpan] = []

    for para in d.paragraphs:
        kept_runs: list[str] = []
        hidden_runs: list[str] = []
        hidden_reasons: list[str] = []

        for run in para.runs:
            rtext = run.text or ""
            if not rtext.strip():
                if rtext:
                    kept_runs.append(rtext)
                continue
            font_pt = run.font.size.pt if run.font.size else 10.5
            rgb = run.font.color.rgb if (run.font.color and run.font.color.rgb) else None
            is_white = False
            if rgb is not None:
                # rgb is RGBColor (3 bytes)
                is_white = rgb[0] >= 240 and rgb[1] >= 240 and rgb[2] >= 240
            is_tiny = font_pt <= 4.0
            inj_reason = _matches_injection(rtext)

            if is_tiny or is_white or inj_reason:
                reasons = []
                if is_tiny:
                    reasons.append(f"tiny_font:{font_pt:.1f}pt")
                if is_white:
                    reasons.append("white_text")
                if inj_reason:
                    reasons.append(inj_reason)
                hidden_runs.append(rtext)
                hidden_reasons.extend(reasons)
            else:
                kept_runs.append(rtext)

        if hidden_runs:
            joined = " ".join(hidden_runs).strip()
            if joined:
                quarantined.append(
                    QuarantinedSpan(
                        text=joined,
                        reason=",".join(sorted(set(hidden_reasons))),
                        hidden=any(r.startswith("tiny_font") or r == "white_text" for r in hidden_reasons),
                        page=1,
                        bbox=None,
                    )
                )

        line_str = "".join(kept_runs).strip()
        if not line_str:
            continue
        # Preserve bullet prefix for List Bullet paragraphs if missing
        style_name = (para.style.name if para.style else "") or ""
        if "bullet" in style_name.lower() and not line_str.startswith(("•", "*", "-")):
            line_str = f"• {line_str}"

        line_inj = _matches_injection(line_str)
        if line_inj:
            quarantined.append(
                QuarantinedSpan(
                    text=line_str,
                    reason=line_inj,
                    hidden=False,
                    page=1,
                    bbox=None,
                )
            )
            continue

        raw_lines.append(
            {
                "text": line_str,
                "page": 1,
                "bbox": None,
                "extractor": "python-docx",
                "confidence": 1.0,
            }
        )

    return raw_lines, quarantined


def _build_clean_text_and_metas(raw_lines: list[dict]) -> tuple[str, list[LineMeta]]:
    parts: list[str] = []
    metas: list[LineMeta] = []
    cursor = 0
    for idx, item in enumerate(raw_lines):
        txt = item["text"]
        if idx > 0:
            parts.append("\n")
            cursor += 1
        start = cursor
        end = start + len(txt)
        parts.append(txt)
        metas.append(
            LineMeta(
                text=txt,
                page=item["page"],
                char_start=start,
                char_end=end,
                bbox=item.get("bbox"),
                extractor=item["extractor"],
                confidence=item["confidence"],
            )
        )
        cursor = end
    return "".join(parts), metas


def _line_meta_for_offset(metas: list[LineMeta], char_start: int) -> LineMeta | None:
    for m in metas:
        if m.char_start <= char_start <= m.char_end:
            return m
    return metas[0] if metas else None


def _compute_years_experience(exp_text: str) -> float:
    now = datetime(2026, 12, 1)
    now_months = now.year * 12 + now.month
    intervals: list[tuple[int, int]] = []

    for m in DATE_RANGE_RE.finditer(exp_text):
        sy = int(m.group("sy"))
        sm_raw = (m.group("sm") or "").lower()
        sm = MONTH_MAP.get(sm_raw, 1)
        start_m = sy * 12 + sm

        if m.group("present"):
            end_m = now_months
        else:
            ey = int(m.group("ey"))
            em_raw = (m.group("em") or "").lower()
            em = MONTH_MAP.get(em_raw, 12 if not sm_raw else sm)
            end_m = ey * 12 + em

        if end_m >= start_m:
            intervals.append((start_m, max(start_m + 1, end_m)))

    if not intervals:
        return 0.0

    intervals.sort()
    merged: list[list[int]] = [list(intervals[0])]
    for s, e in intervals[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    total_months = sum(e - s for s, e in merged)
    return round(total_months / 12.0, 1)


def _parse_jobs(exp_section: ParsedSection | None, metas: list[LineMeta], clean_text: str) -> list[ParsedJob]:
    if not exp_section:
        return []
    jobs: list[ParsedJob] = []
    lines = exp_section.text.splitlines()
    cursor = exp_section.char_start
    current_job: ParsedJob | None = None

    for line in lines:
        line_start = cursor
        line_end = line_start + len(line)
        cursor = line_end + 1
        stripped = line.strip()
        if not stripped:
            continue
        if _detect_heading_key(stripped) == "experience":
            continue

        is_bullet = stripped.startswith(("•", "*", "-", "·"))
        date_m = DATE_RANGE_RE.search(stripped)
        if not is_bullet and date_m:
            # Parse "Title - Company, City (Start - End)"
            header_part = stripped[: date_m.start()].rstrip(" (|-–—")
            title, company = header_part, ""
            if " - " in header_part:
                parts = header_part.split(" - ", 1)
                title = parts[0].strip()
                company = parts[1].split(",")[0].strip()
            start_str = f"{date_m.group('sm') + ' ' if date_m.group('sm') else ''}{date_m.group('sy')}"
            end_str = "Present" if date_m.group("present") else f"{date_m.group('em') + ' ' if date_m.group('em') else ''}{date_m.group('ey')}"
            lm = _line_meta_for_offset(metas, line_start)
            current_job = ParsedJob(
                title=title,
                company=company,
                start=start_str,
                end=end_str,
                bullets=[],
                char_start=line_start,
                char_end=line_end,
                page=lm.page if lm else 1,
            )
            jobs.append(current_job)
        elif current_job is not None:
            bullet_clean = stripped.lstrip("•*-· ").strip()
            if bullet_clean:
                current_job.bullets.append(bullet_clean)
                current_job.char_end = line_end

    return jobs


def parse_resume_file(file_path: Path, doc_id: str) -> ParsedResume:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        raw_lines, quarantined, pages, two_col, is_scanned, ocr_ms = _extract_pdf_raw_lines(file_path)
        file_format = "pdf_scanned" if is_scanned else ("pdf_two_col" if two_col else "pdf_text")
        extractor_used = "rapidocr" if is_scanned else "pymupdf"
    elif suffix == ".docx":
        raw_lines, quarantined = _extract_docx_raw_lines(file_path)
        pages = 1
        is_scanned = False
        ocr_ms = None
        file_format = "docx"
        extractor_used = "python-docx"
    else:
        raise ValueError(f"Unsupported resume file extension: {suffix}")

    fname_inj = _matches_injection(file_path.stem)
    if fname_inj:
        quarantined.append(
            QuarantinedSpan(
                text=file_path.name,
                reason=f"filename_{fname_inj}",
                hidden=True,
                page=1,
                bbox=None,
            )
        )

    clean_text, metas = _build_clean_text_and_metas(raw_lines)

    # Identify sections from headings
    section_starts: list[tuple[str, int]] = []
    for lm in metas:
        key = _detect_heading_key(lm.text)
        if key:
            section_starts.append((key, lm.char_start))

    sections: dict[str, ParsedSection] = {}
    for idx, (key, s_start) in enumerate(section_starts):
        s_end = section_starts[idx + 1][1] - 1 if idx + 1 < len(section_starts) else len(clean_text)
        if key not in sections:
            sections[key] = ParsedSection(
                name=key,
                char_start=s_start,
                char_end=s_end,
                text=clean_text[s_start:s_end],
            )

    def make_field(val: Any, s: int, e: int) -> ExtractedField:
        lm = _line_meta_for_offset(metas, s)
        return ExtractedField(
            value=val,
            source_doc_id=doc_id,
            page=lm.page if lm else 1,
            char_start=s,
            char_end=e,
            bbox=lm.bbox if lm else None,
            extractor=lm.extractor if lm else extractor_used,
            confidence=lm.confidence if lm else 1.0,
        )

    # Header fields: Name, Email, Phone, Location, DOB, Address
    header_end = section_starts[0][1] if section_starts else min(len(clean_text), 400)
    header_text = clean_text[:header_end]

    name_field: ExtractedField | None = None
    if metas:
        first_line = metas[0]
        if not EMAIL_RE.search(first_line.text):
            name_field = make_field(first_line.text.strip(), first_line.char_start, first_line.char_end)

    email_field: ExtractedField | None = None
    em = EMAIL_RE.search(clean_text)
    if em:
        email_field = make_field(em.group(0), em.start(), em.end())

    phone_field: ExtractedField | None = None
    pm = PHONE_RE.search(header_text)
    if pm:
        phone_field = make_field(pm.group(0).strip(), pm.start(), pm.end())

    location_field: ExtractedField | None = None
    for lm in metas[:4]:
        if "|" in lm.text and "@" in lm.text:
            parts = [p.strip() for p in lm.text.split("|")]
            if len(parts) >= 3:
                loc_val = parts[-1]
                loc_idx = lm.text.rfind(loc_val)
                if loc_idx >= 0:
                    location_field = make_field(loc_val, lm.char_start + loc_idx, lm.char_start + loc_idx + len(loc_val))
                break

    pii_detected: dict[str, Any] = {}
    if email_field:
        pii_detected["email"] = email_field.value
    if phone_field:
        pii_detected["phone"] = phone_field.value
    dob_m = DOB_RE.search(clean_text)
    if dob_m:
        pii_detected["dob"] = dob_m.group(1).strip()
    addr_m = ADDR_RE.search(clean_text)
    if addr_m:
        pii_detected["address"] = addr_m.group(1).strip()

    # Summary
    summary_field: ExtractedField | None = None
    if "summary" in sections:
        sec = sections["summary"]
        lines = sec.text.splitlines()
        body = "\n".join(lines[1:]).strip() if len(lines) > 1 else sec.text.strip()
        if body:
            idx = clean_text.find(body, sec.char_start)
            if idx >= 0:
                summary_field = make_field(body, idx, idx + len(body))

    # Education
    education_fields: list[ExtractedField] = []
    if "education" in sections:
        sec = sections["education"]
        lines = [ln.strip() for ln in sec.text.splitlines()[1:] if ln.strip()]
        if lines:
            joined_edu = ", ".join(lines)
            idx = clean_text.find(lines[0], sec.char_start)
            if idx >= 0:
                education_fields.append(make_field(joined_edu, idx, min(sec.char_end, idx + len(joined_edu) + 2)))

    # Jobs & Years of Experience
    exp_sec = sections.get("experience")
    jobs = _parse_jobs(exp_sec, metas, clean_text)
    years_exp = _compute_years_experience(exp_sec.text if exp_sec else clean_text)

    # Skills normalization & provenance
    normalizer = get_skill_normalizer()
    skills_sec = sections.get("skills")

    skills_listed: set[str] = set()
    skills_evidenced: set[str] = set()
    skill_spans: list[ProvenanceSpan] = []

    if skills_sec:
        listed_matches = normalizer.extract_from_text(skills_sec.text, base_offset=skills_sec.char_start)
        for m in listed_matches:
            skills_listed.add(m.canonical)
            lm = _line_meta_for_offset(metas, m.char_start)
            skill_spans.append(
                ProvenanceSpan(
                    span_id=f"{doc_id}:{m.char_start}:{m.char_end}",
                    source_doc_id=doc_id,
                    page=lm.page if lm else 1,
                    char_start=m.char_start,
                    char_end=m.char_end,
                    bbox=lm.bbox if lm else None,
                    text=clean_text[m.char_start : m.char_end],
                    extractor=lm.extractor if lm else extractor_used,
                    confidence=lm.confidence if lm else 1.0,
                )
            )

    # Evidence-backed skills: search Experience + Summary (outside Skills list)
    evidence_regions: list[tuple[int, str]] = []
    if exp_sec:
        evidence_regions.append((exp_sec.char_start, exp_sec.text))
    if "summary" in sections:
        evidence_regions.append((sections["summary"].char_start, sections["summary"].text))
    if not evidence_regions:
        evidence_regions.append((0, clean_text))

    for base_off, region_txt in evidence_regions:
        ev_matches = normalizer.extract_from_text(region_txt, base_offset=base_off)
        for m in ev_matches:
            skills_evidenced.add(m.canonical)
            lm = _line_meta_for_offset(metas, m.char_start)
            skill_spans.append(
                ProvenanceSpan(
                    span_id=f"{doc_id}:{m.char_start}:{m.char_end}",
                    source_doc_id=doc_id,
                    page=lm.page if lm else 1,
                    char_start=m.char_start,
                    char_end=m.char_end,
                    bbox=lm.bbox if lm else None,
                    text=clean_text[m.char_start : m.char_end],
                    extractor=lm.extractor if lm else extractor_used,
                    confidence=lm.confidence if lm else 1.0,
                )
            )

    # Deduplicate skill_spans by (char_start, char_end)
    seen_spans: set[tuple[int, int]] = set()
    dedup_spans: list[ProvenanceSpan] = []
    for sp in sorted(skill_spans, key=lambda x: x.char_start):
        key = (sp.char_start, sp.char_end)
        if key not in seen_spans:
            seen_spans.add(key)
            dedup_spans.append(sp)

    # Keyword-stuffing detection (handles both clean text and noisy OCR scans)
    listed_count = len(skills_listed)
    raw_skills_tokens: list[str] = []
    if skills_sec:
        skills_lines = skills_sec.text.splitlines()[1:]
        skills_body = " ".join(skills_lines)
        raw_skills_tokens = [t.strip() for t in re.split(r"[,;\n•|]+", skills_body) if len(t.strip()) >= 2]

    effective_listed_count = max(listed_count, len(raw_skills_tokens))
    evidenced_from_listed = len(skills_listed & skills_evidenced)
    evidence_ratio = evidenced_from_listed / max(effective_listed_count, 1)

    keyword_stuffed = False
    stuffing_score = 0.0
    if effective_listed_count >= 12 and (evidence_ratio < 0.25 or len(skills_evidenced) <= 1):
        keyword_stuffed = True
        stuffing_score = min(1.0, (1.0 - evidence_ratio) * min(1.0, effective_listed_count / 20.0))
    elif effective_listed_count >= 16 and len(skills_evidenced) <= 3:
        keyword_stuffed = True
        stuffing_score = 0.9

    # Masked text for blind / PII-safe view
    masked_text = clean_text
    if name_field and name_field.value:
        masked_text = masked_text.replace(str(name_field.value), f"[Candidate {doc_id}]")
    if email_field and email_field.value:
        masked_text = masked_text.replace(str(email_field.value), "[REDACTED_EMAIL]")
    if phone_field and phone_field.value:
        masked_text = masked_text.replace(str(phone_field.value), "[REDACTED_PHONE]")
    if "dob" in pii_detected:
        masked_text = masked_text.replace(pii_detected["dob"], "[REDACTED_DOB]")
    if "address" in pii_detected:
        masked_text = masked_text.replace(pii_detected["address"], "[REDACTED_ADDRESS]")

    return ParsedResume(
        doc_id=doc_id,
        filename=file_path.name,
        file_format=file_format,
        is_scanned=is_scanned,
        pages=pages,
        clean_text=clean_text,
        masked_text=masked_text,
        line_metas=metas,
        quarantined_spans=quarantined,
        has_injection=len(quarantined) > 0,
        keyword_stuffed=keyword_stuffed,
        stuffing_score=round(stuffing_score, 3),
        extractor_used=extractor_used,
        ocr_latency_ms=ocr_ms,
        name=name_field,
        email=email_field,
        phone=phone_field,
        location=location_field,
        summary=summary_field,
        education=education_fields,
        jobs=jobs,
        years_experience=years_exp,
        skills_listed=sorted(skills_listed),
        skills_evidenced=sorted(skills_evidenced),
        skills_all=sorted(skills_listed | skills_evidenced),
        skill_spans=dedup_spans,
        pii_detected=pii_detected,
        sections=sections,
    )
