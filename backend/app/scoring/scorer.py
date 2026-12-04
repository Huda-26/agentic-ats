from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.app.core.config import load_scoring_config
from backend.app.schemas.contracts import Subscores


@dataclass
class CriterionEval:
    criterion: str
    kind: str  # "must_have" | "nice_to_have" | "experience"
    matched_skills: list[str]
    evidenced_skills: list[str]
    listed_only_skills: list[str]
    status: str  # "met" | "partial" | "gap"
    score: float
    note: str


@dataclass
class ScoredResult:
    overall_score: float
    subscores: Subscores
    weights: dict[str, float]
    must_have_gaps: list[str]
    must_have_capped: bool
    criteria_evals: list[CriterionEval]
    scoring_config_version: str


class DecomposedScorer:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.cfg = config or load_scoring_config()
        self.version: str = self.cfg.get("version", "scoring-v1.0.0")
        self.weights: dict[str, float] = dict(self.cfg["weights"])
        self.penalties_cfg: dict[str, float] = dict(self.cfg["penalties"])
        self.gate_cfg: dict[str, float] = dict(self.cfg["must_have_gate"])

    def score_candidate(
        self,
        jd: dict[str, Any],
        skills_listed: list[str],
        skills_evidenced: list[str],
        years_experience: float,
        semantic_relevance: float,
        keyword_stuffed: bool,
        stuffing_score: float,
        has_injection: bool,
    ) -> ScoredResult:
        listed_set = set(skills_listed)
        evidenced_set = set(skills_evidenced)

        must_groups: list[list[str]] = jd.get("must_have_groups", [])
        nice_skills: list[str] = jd.get("nice_to_have", [])
        min_years = float(jd.get("min_years", 0) or 0)

        criteria_evals: list[CriterionEval] = []
        must_scores: list[float] = []
        must_have_gaps: list[str] = []

        total_matched_skills = 0
        total_evidenced_skills = 0

        for group in must_groups:
            label = " OR ".join(group)
            ev = [s for s in group if s in evidenced_set]
            li_only = [s for s in group if s in listed_set and s not in evidenced_set]

            if ev:
                st, sc = "met", 1.0
                total_matched_skills += 1
                total_evidenced_skills += 1
                note = f"Evidenced in experience/summary: {', '.join(ev)}"
            elif li_only and not keyword_stuffed:
                st, sc = "partial", 0.65
                total_matched_skills += 1
                note = f"Listed in skills section without bullet evidence: {', '.join(li_only)}"
            elif li_only and keyword_stuffed:
                st, sc = "gap", 0.0
                must_have_gaps.append(label)
                note = f"Discounted due to keyword stuffing (no supporting experience): {', '.join(li_only)}"
            else:
                st, sc = "gap", 0.0
                must_have_gaps.append(label)
                note = f"Missing required skill group: {label}"

            must_scores.append(sc)
            criteria_evals.append(
                CriterionEval(
                    criterion=f"Must-have: {label}",
                    kind="must_have",
                    matched_skills=ev + li_only,
                    evidenced_skills=ev,
                    listed_only_skills=li_only,
                    status=st,
                    score=sc,
                    note=note,
                )
            )

        must_have_coverage = sum(must_scores) / len(must_scores) if must_scores else 1.0

        # Experience fit
        if min_years <= 0:
            exp_fit = 1.0
            exp_status = "met"
            exp_note = f"{years_experience:.1f} years experience (no minimum required)"
        else:
            exp_fit = min(1.0, years_experience / min_years)
            if years_experience >= min_years:
                exp_status = "met"
                exp_note = f"{years_experience:.1f} years meets {min_years:.0f}+ years minimum"
            elif years_experience >= min_years * 0.6:
                exp_status = "partial"
                exp_note = f"{years_experience:.1f} years vs {min_years:.0f}+ years minimum"
            else:
                exp_status = "gap"
                exp_note = f"{years_experience:.1f} years below {min_years:.0f}+ years minimum"

        criteria_evals.append(
            CriterionEval(
                criterion=f"Experience: {min_years:.0f}+ years",
                kind="experience",
                matched_skills=[],
                evidenced_skills=[],
                listed_only_skills=[],
                status=exp_status,
                score=round(exp_fit, 4),
                note=exp_note,
            )
        )

        # Nice to have coverage
        nice_scores: list[float] = []
        for skill in nice_skills:
            if skill in evidenced_set:
                st, sc = "met", 1.0
                total_matched_skills += 1
                total_evidenced_skills += 1
                note = f"Evidenced in experience/summary: {skill}"
            elif skill in listed_set and not keyword_stuffed:
                st, sc = "partial", 0.6
                total_matched_skills += 1
                note = f"Listed in skills section: {skill}"
            else:
                st, sc = "gap", 0.0
                note = f"Not observed: {skill}"
            nice_scores.append(sc)
            criteria_evals.append(
                CriterionEval(
                    criterion=f"Nice-to-have: {skill}",
                    kind="nice_to_have",
                    matched_skills=[skill] if sc > 0 else [],
                    evidenced_skills=[skill] if st == "met" else [],
                    listed_only_skills=[skill] if st == "partial" else [],
                    status=st,
                    score=sc,
                    note=note,
                )
            )

        nice_cov = sum(nice_scores) / len(nice_scores) if nice_scores else 0.0
        evidence_strength = (
            (total_evidenced_skills / total_matched_skills) if (total_matched_skills > 0 and not keyword_stuffed) else 0.0
        )

        stuffing_pen = round(
            stuffing_score * float(self.penalties_cfg.get("stuffing_penalty_max", 0.25)) if keyword_stuffed else 0.0,
            4,
        )
        inj_pen = round(
            float(self.penalties_cfg.get("injection_flag_penalty", 0.15)) if has_injection else 0.0,
            4,
        )

        subscores = Subscores(
            must_have_coverage=round(must_have_coverage, 4),
            experience_fit=round(exp_fit, 4),
            semantic_relevance=round(min(1.0, max(0.0, semantic_relevance)), 4),
            evidence_strength=round(evidence_strength, 4),
            nice_to_have_coverage=round(nice_cov, 4),
            stuffing_penalty=stuffing_pen,
            injection_flag_penalty=inj_pen,
        )

        raw = (
            self.weights["must_have_coverage"] * subscores.must_have_coverage
            + self.weights["experience_fit"] * subscores.experience_fit
            + self.weights["semantic_relevance"] * subscores.semantic_relevance
            + self.weights["evidence_strength"] * subscores.evidence_strength
            + self.weights["nice_to_have_coverage"] * subscores.nice_to_have_coverage
            - subscores.stuffing_penalty
            - subscores.injection_flag_penalty
        )
        raw = min(1.0, max(0.0, raw))

        must_have_capped = False
        cap = float(self.gate_cfg.get("cap_if_missing_must_have", 0.59))
        if must_have_gaps and raw > cap:
            raw = cap
            must_have_capped = True

        return ScoredResult(
            overall_score=round(raw, 4),
            subscores=subscores,
            weights=self.weights,
            must_have_gaps=must_have_gaps,
            must_have_capped=must_have_capped,
            criteria_evals=criteria_evals,
            scoring_config_version=self.version,
        )
