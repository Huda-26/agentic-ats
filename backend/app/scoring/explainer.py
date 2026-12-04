from __future__ import annotations

import re
from typing import Any

from backend.app.ingest.normalizer import get_skill_normalizer
from backend.app.ingest.parser import DATE_RANGE_RE, LineMeta
from backend.app.schemas.contracts import CandidateExplanation, CriterionEvidence, ProvenanceSpan
from backend.app.scoring.scorer import ScoredResult


def _find_experience_spans(doc_id: str, clean_text: str, line_metas: list[LineMeta]) -> list[ProvenanceSpan]:
    spans: list[ProvenanceSpan] = []
    for lm in line_metas:
        if DATE_RANGE_RE.search(lm.text):
            exact = clean_text[lm.char_start : lm.char_end]
            spans.append(
                ProvenanceSpan(
                    span_id=f"{doc_id}:{lm.char_start}:{lm.char_end}",
                    source_doc_id=doc_id,
                    page=lm.page,
                    char_start=lm.char_start,
                    char_end=lm.char_end,
                    bbox=lm.bbox,
                    text=exact,
                    extractor=lm.extractor,
                    confidence=lm.confidence,
                )
            )
    return spans[:3]


def build_explanation(
    doc_id: str,
    clean_text: str,
    line_metas: list[LineMeta],
    skill_spans: list[ProvenanceSpan],
    scored: ScoredResult,
    model_ids_used: list[str],
    index_version: str,
    trace_id: str | None = None,
) -> CandidateExplanation:
    normalizer = get_skill_normalizer()

    # Map canonical skill -> list of ProvenanceSpan
    spans_by_skill: dict[str, list[ProvenanceSpan]] = {}
    for sp in skill_spans:
        canon = normalizer.normalize_term(sp.text)
        if not canon:
            # Find matching skill inside span text
            found = normalizer.extract_from_text(sp.text, base_offset=sp.char_start)
            for fm in found:
                spans_by_skill.setdefault(fm.canonical, []).append(
                    ProvenanceSpan(
                        span_id=f"{doc_id}:{fm.char_start}:{fm.char_end}",
                        source_doc_id=doc_id,
                        page=sp.page,
                        char_start=fm.char_start,
                        char_end=fm.char_end,
                        bbox=sp.bbox,
                        text=clean_text[fm.char_start : fm.char_end],
                        extractor=sp.extractor,
                        confidence=sp.confidence,
                    )
                )
        else:
            # Ensure span text matches clean_text slice verbatim
            verified_text = clean_text[sp.char_start : sp.char_end]
            spans_by_skill.setdefault(canon, []).append(
                sp.model_copy(update={"text": verified_text})
            )

    exp_spans = _find_experience_spans(doc_id, clean_text, line_metas)

    criteria: list[CriterionEvidence] = []
    for ce in scored.criteria_evals:
        ev_spans: list[ProvenanceSpan] = []
        if ce.kind == "experience":
            ev_spans = exp_spans
        else:
            for skill in ce.matched_skills:
                ev_spans.extend(spans_by_skill.get(skill, [])[:2])
        # Deduplicate while preserving order
        seen: set[tuple[int, int]] = set()
        deduped: list[ProvenanceSpan] = []
        for sp in ev_spans:
            key = (sp.char_start, sp.char_end)
            if key not in seen and 0 <= sp.char_start < sp.char_end <= len(clean_text):
                seen.add(key)
                deduped.append(sp)

        criteria.append(
            CriterionEvidence(
                criterion=ce.criterion,
                status=ce.status,  # type: ignore[arg-type]
                evidence=deduped[:4],
                note=ce.note,
            )
        )

    return CandidateExplanation(
        resume_id=doc_id,
        overall_score=scored.overall_score,
        subscores=scored.subscores,
        weights=scored.weights,
        criteria=criteria,
        must_have_gaps=scored.must_have_gaps,
        model_ids_used=model_ids_used,
        index_version=index_version,
        scoring_config_version=scored.scoring_config_version,
        trace_id=trace_id,
    )


def verify_explanation_spans(explanation: CandidateExplanation, clean_text: str) -> tuple[bool, list[str]]:
    """Verify every evidence span's text matches clean_text[char_start:char_end] verbatim."""
    errors: list[str] = []
    for crit in explanation.criteria:
        for sp in crit.evidence:
            if sp.char_start < 0 or sp.char_end > len(clean_text) or sp.char_start >= sp.char_end:
                errors.append(f"Invalid bounds ({sp.char_start}, {sp.char_end}) for {crit.criterion}")
                continue
            actual = clean_text[sp.char_start : sp.char_end]
            if actual != sp.text:
                errors.append(
                    f"Span mismatch for {crit.criterion}: expected {sp.text!r}, got {actual!r}"
                )
    return len(errors) == 0, errors
