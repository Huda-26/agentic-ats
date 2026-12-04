from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.db.models import Job, RankedCandidate, RankingRun, Resume, User
from backend.app.ingest.normalizer import get_skill_normalizer
from backend.app.llm.router import LLMRouter


class InterviewerAgent:
    """Generates tailored technical & behavioral questions grounded in verified spans and gaps."""

    name = "InterviewerAgent"

    def run(
        self,
        db: Session,
        *,
        run: RankingRun,
        job: Job,
        rc: RankedCandidate,
        resume: Resume,
        actor: User,
    ) -> dict[str, Any]:
        exp = json.loads(rc.explanation_json)
        criteria = exp.get("criteria", [])
        met = [c for c in criteria if c["status"] == "met"]
        partial = [c for c in criteria if c["status"] == "partial"]
        gaps = [c for c in criteria if c["status"] == "gap"]

        evidence_payload = {
            "job_title": job.title,
            "min_years": job.min_years,
            "candidate_id": resume.id,
            "years_experience": resume.years_experience,
            "met_criteria": [
                {"criterion": c["criterion"], "span_ids": [e.get("span_id") for e in c.get("evidence", [])], "note": c["note"]}
                for c in met[:5]
            ],
            "partial_criteria": [{"criterion": c["criterion"], "note": c["note"]} for c in partial[:4]],
            "gap_criteria": [{"criterion": c["criterion"], "note": c["note"]} for c in gaps[:4]],
        }

        def _fallback() -> dict[str, Any]:
            questions: list[dict[str, Any]] = []
            for c in gaps[:2]:
                clean_name = c["criterion"].replace("Must-have: ", "").replace("Nice-to-have: ", "")
                questions.append(
                    {
                        "category": "Gap Probe",
                        "target_criterion": c["criterion"],
                        "question": f"We did not observe direct experience with {clean_name} in your resume. Have you used it or an equivalent tool in production, and how would you ramp up on it?",
                        "what_to_look_for": f"Concrete hands-on examples or transferable fundamentals for {clean_name}.",
                        "cited_spans": [],
                    }
                )
            for c in partial[:2]:
                clean_name = c["criterion"].replace("Must-have: ", "").replace("Nice-to-have: ", "")
                spans = [e.get("span_id") for e in c.get("evidence", []) if e.get("span_id")]
                questions.append(
                    {
                        "category": "Verification Probe (Listed-Only Skill)",
                        "target_criterion": c["criterion"],
                        "question": f"You listed {clean_name} in your skills section. Walk us through a concrete project where you applied {clean_name} and a tricky issue you debugged.",
                        "what_to_look_for": "Ownership, production trade-offs, and debugging depth beyond surface familiarity.",
                        "cited_spans": spans,
                    }
                )
            for c in met[:2]:
                clean_name = c["criterion"].replace("Must-have: ", "").replace("Nice-to-have: ", "")
                spans = [e.get("span_id") for e in c.get("evidence", []) if e.get("span_id")]
                quote = c["evidence"][0]["text"] if c.get("evidence") else clean_name
                questions.append(
                    {
                        "category": "Deep-Dive Verification",
                        "target_criterion": c["criterion"],
                        "question": f"Your resume highlights '{quote}' for {clean_name}. What architectural decisions and performance or reliability trade-offs did you make there?",
                        "what_to_look_for": "Clear system reasoning, metrics/outcomes, and depth proportional to claimed seniority.",
                        "cited_spans": spans,
                    }
                )
            if not questions:
                questions.append(
                    {
                        "category": "Role Fit",
                        "target_criterion": f"Experience ({job.min_years}+ yrs)",
                        "question": f"Walk us through the most complex deliverable in your {resume.years_experience} years of experience relevant to {job.title}.",
                        "what_to_look_for": "End-to-end ownership and measurable impact.",
                        "cited_spans": [],
                    }
                )
            return {
                "candidate_id": resume.id,
                "job_title": job.title,
                "questions": questions,
            }

        res = LLMRouter().generate_json(
            db,
            task_name="interview_kit",
            system_prompt=(
                "You are an expert technical interviewer. Generate 4-6 grounded interview questions "
                "using ONLY the provided verified evidence and gaps. Return JSON: "
                "{candidate_id, job_title, questions: [{category, target_criterion, question, what_to_look_for, cited_spans}]}."
            ),
            evidence_payload=evidence_payload,
            fallback_builder=_fallback,
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="interview_kit_generated",
            resource_type="ranked_candidate",
            resource_id=f"{run.id}:{resume.id}",
            model_ids=[res.model_id],
            after_state={"question_count": len(res.content.get("questions", [])), "provider": res.provider},
        )
        db.commit()
        return {
            **res.content,
            "model_id_used": res.model_id,
            "provider": res.provider,
            "latency_ms": res.latency_ms,
            "used_fallback": res.used_fallback,
        }


class RecruiterBriefAgent:
    """Produces a 3-section executive brief and human-reviewed draft outreach email."""

    name = "RecruiterBriefAgent"

    def run(
        self,
        db: Session,
        *,
        run: RankingRun,
        job: Job,
        rc: RankedCandidate,
        resume: Resume,
        actor: User,
    ) -> dict[str, Any]:
        exp = json.loads(rc.explanation_json)
        sub = json.loads(rc.subscores_json)
        gaps = json.loads(rc.must_have_gaps_json)
        flags = json.loads(rc.flags_json)
        display_name = f"Candidate {resume.id}" if run.blind_mode else (resume.name or resume.id)

        met_spans = []
        for c in exp.get("criteria", []):
            if c["status"] == "met" and c.get("evidence"):
                sp = c["evidence"][0]
                met_spans.append(f"{c['criterion']} ({sp.get('span_id')}): \"{sp.get('text')}\"")

        evidence_payload = {
            "candidate_name": display_name,
            "job_title": job.title,
            "rank": rc.rank,
            "overall_score": rc.overall_score,
            "subscores": sub,
            "must_have_gaps": gaps,
            "flags": flags,
            "met_highlights": met_spans[:5],
            "years_experience": resume.years_experience,
            "min_years": job.min_years,
        }

        def _fallback() -> dict[str, Any]:
            strengths = met_spans[:3] or [f"{resume.years_experience} years total experience"]
            risks = []
            if gaps:
                risks.append(f"Missing required must-have groups: {', '.join(gaps)}")
            if resume.years_experience < job.min_years:
                risks.append(f"Experience ({resume.years_experience}y) is below {job.min_years}y target")
            if flags.get("keyword_stuffed"):
                risks.append("Flagged for keyword stuffing (listed skills lack bullet evidence)")
            if flags.get("has_injection"):
                risks.append("Prompt-injection text quarantined during ingestion")
            if not risks:
                risks.append("No critical must-have gaps or integrity flags observed.")

            recommended_step = (
                "Invite to technical screen (requires recruiter confirmation)"
                if not gaps and not flags.get("keyword_stuffed") and rc.overall_score >= 0.65
                else "Hold / queue for Approver review before any rejection notice"
            )
            if not gaps and not flags.get("keyword_stuffed"):
                draft_subject = f"Next steps for {job.title} at {job.company}"
                draft_body = (
                    f"Hi {display_name},\n\n"
                    f"Thank you for applying to {job.title} at {job.company}. "
                    f"We were impressed by your background ({', '.join(s.split(':')[0] for s in strengths[:2])}) "
                    f"and would love to schedule a 30-minute technical conversation.\n\n"
                    f"Best regards,\n{job.company} Recruiting Team"
                )
            else:
                draft_subject = f"Update on your {job.title} application at {job.company}"
                draft_body = (
                    f"Hi {display_name},\n\n"
                    f"Thank you for your interest in {job.title} at {job.company}. "
                    f"At this stage we are prioritizing candidates with deeper hands-on alignment in "
                    f"{', '.join(gaps) if gaps else 'our core production requirements'}.\n\n"
                    f"Best regards,\n{job.company} Recruiting Team"
                )

            return {
                "executive_summary": f"Rank #{rc.rank} ({rc.overall_score * 100:.1f}%) for {job.title} with {resume.years_experience}y experience.",
                "strengths": strengths,
                "risks_and_gaps": risks,
                "recommended_next_step": recommended_step,
                "draft_outreach": {
                    "requires_human_approval": True,
                    "subject": draft_subject,
                    "body": draft_body,
                },
            }

        res = LLMRouter().generate_json(
            db,
            task_name="recruiter_brief",
            system_prompt=(
                "You are an executive recruiting analyst. Summarize ONLY from verified evidence and produce a "
                "courteous draft outreach email (marked requires_human_approval=true). Return JSON: "
                "{executive_summary, strengths: [str], risks_and_gaps: [str], recommended_next_step, draft_outreach: {requires_human_approval, subject, body}}."
            ),
            evidence_payload=evidence_payload,
            fallback_builder=_fallback,
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="recruiter_brief_generated",
            resource_type="ranked_candidate",
            resource_id=f"{run.id}:{resume.id}",
            model_ids=[res.model_id],
            after_state={"provider": res.provider},
        )
        db.commit()
        return {
            **res.content,
            "model_id_used": res.model_id,
            "provider": res.provider,
            "latency_ms": res.latency_ms,
            "used_fallback": res.used_fallback,
        }


class JDAdvisorAgent:
    """Reviews job descriptions for unrealistic gates, missing aliases, and exclusionary phrasing."""

    name = "JDAdvisorAgent"

    EXCLUSIONARY_TERMS = [
        ("rockstar", "Use 'experienced engineer' or specify concrete technical outcomes."),
        ("ninja", "Use specific role title and required competencies."),
        ("guru", "Replace with concrete domain expertise."),
        ("young", "Remove age-related phrasing to avoid bias."),
        ("digital native", "Replace with specific tool proficiency."),
    ]

    def run(self, db: Session, *, job: Job, actor: User) -> dict[str, Any]:
        must_groups = json.loads(job.must_have_groups_json or "[]")
        nice_to_have = json.loads(job.nice_to_have_json or "[]")
        normalizer = get_skill_normalizer()

        evidence_payload = {
            "job_id": job.id,
            "title": job.title,
            "min_years": job.min_years,
            "must_have_groups": must_groups,
            "nice_to_have": nice_to_have,
            "raw_text": job.raw_text[:2500],
        }

        def _fallback() -> dict[str, Any]:
            findings: list[dict[str, str]] = []
            if len(must_groups) > 5:
                findings.append(
                    {
                        "severity": "warning",
                        "category": "Overly Narrow Gate",
                        "message": f"{len(must_groups)} separate must-have groups may over-cap qualified candidates at 59%. Consider moving specialized tools to nice-to-have.",
                    }
                )
            if "junior" in job.title.lower() and job.min_years > 2:
                findings.append(
                    {
                        "severity": "warning",
                        "category": "Experience Contradiction",
                        "message": f"Title mentions Junior but requires {job.min_years}+ years of experience.",
                    }
                )
            raw_lower = (job.raw_text or "").lower()
            for term, suggestion in self.EXCLUSIONARY_TERMS:
                if re.search(rf"\b{re.escape(term)}\b", raw_lower):
                    findings.append(
                        {
                            "severity": "warning",
                            "category": "Inclusive Language",
                            "message": f"Term '{term}' detected: {suggestion}",
                        }
                    )

            # JobClarityAgent checks: compensation transparency & multi-role "unicorn" bundling
            has_pay_band = bool(
                re.search(r"(\$[\d,]+|\b\d{2,3}k\b|\bcompensation\b|\bsalary\b|\bpay range\b)", raw_lower)
            )
            if not has_pay_band:
                findings.append(
                    {
                        "severity": "info",
                        "category": "Pay Transparency",
                        "message": "No salary or compensation range detected in JD. Including pay bands boosts equitable public applications.",
                    }
                )

            flat_skills = [s for g in must_groups for s in g]
            if len(flat_skills) >= 9:
                findings.append(
                    {
                        "severity": "warning",
                        "category": "Unicorn Scope Risk",
                        "message": f"{len(flat_skills)} skills in must-have groups risks bundling multiple roles. Consider narrowing core gates.",
                    }
                )

            # Suggest unmapped skills found in raw_text
            extracted = normalizer.extract_from_text(job.raw_text or "")
            existing_flat = {s for g in must_groups for s in g} | set(nice_to_have)
            suggested_skills = []
            for m in extracted:
                if m.canonical not in existing_flat and m.canonical not in suggested_skills:
                    suggested_skills.append(m.canonical)

            if not findings:
                findings.append(
                    {
                        "severity": "ok",
                        "category": "Criteria Health",
                        "message": f"Criteria look balanced ({len(must_groups)} must-have groups, {job.min_years}+ years, clean inclusive wording).",
                    }
                )

            score = 100
            for f in findings:
                if f["severity"] == "warning":
                    score -= 18
                elif f["severity"] == "info":
                    score -= 8
            score = max(35, min(100, score))

            return {
                "job_id": job.id,
                "fairness_score": score,
                "verified_fair_badge": score >= 80,
                "has_pay_transparency": has_pay_band,
                "findings": findings,
                "suggested_additional_skills": suggested_skills[:5],
            }

        res = LLMRouter().generate_json(
            db,
            task_name="jd_advisor",
            system_prompt=(
                "You are a structured hiring criteria advisor. Audit the JD for overly narrow must-have gates, "
                "experience contradictions, exclusionary terms, and missing skills. Return JSON: "
                "{job_id, findings: [{severity, category, message}], suggested_additional_skills: [str]}."
            ),
            evidence_payload=evidence_payload,
            fallback_builder=_fallback,
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="jd_advised",
            resource_type="job",
            resource_id=job.id,
            model_ids=[res.model_id],
            after_state={"finding_count": len(res.content.get("findings", [])), "provider": res.provider},
        )
        db.commit()
        return {
            **res.content,
            "model_id_used": res.model_id,
            "provider": res.provider,
            "latency_ms": res.latency_ms,
            "used_fallback": res.used_fallback,
        }
