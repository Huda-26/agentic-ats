from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.audit.service import record_audit_event
from backend.app.core.config import load_scoring_config
from backend.app.db.models import Approval, Job, RankedCandidate, RankingRun, Resume, User
from backend.app.ingest.parser import parse_resume_file
from backend.app.llm.router import LLMRouter
from backend.app.scoring.scorer import DecomposedScorer


# Domain skill-adjacency clusters built around data/taxonomy/skills.yaml
SKILL_ADJACENCY: dict[str, list[tuple[str, float, str]]] = {
    "Python": [("FastAPI", 0.75, "Python ecosystem"), ("Django", 0.75, "Python ecosystem"), ("Flask", 0.75, "Python ecosystem")],
    "FastAPI": [("Django", 0.85, "Python async/web framework"), ("Flask", 0.85, "Python micro-framework"), ("REST APIs", 0.8, "HTTP API design")],
    "Django": [("FastAPI", 0.85, "Python web framework"), ("Flask", 0.85, "Python web framework"), ("PostgreSQL", 0.65, "Relational ORM workflows")],
    "Flask": [("FastAPI", 0.88, "Minimal Python HTTP routing"), ("Django", 0.78, "Python web backend")],
    "PostgreSQL": [("MySQL", 0.9, "Relational SQL & indexing"), ("SQL", 0.92, "Core SQL querying"), ("Redis", 0.55, "Data layer engineering")],
    "MySQL": [("PostgreSQL", 0.9, "Relational SQL & schema design"), ("SQL", 0.92, "Core SQL querying")],
    "SQL": [("PostgreSQL", 0.85, "Relational database implementation"), ("MySQL", 0.85, "Relational database implementation")],
    "Docker": [("Kubernetes", 0.78, "Container packaging & runtime"), ("CI/CD", 0.7, "Automated build & release")],
    "Kubernetes": [("Docker", 0.9, "Container runtime fundamentals"), ("AWS", 0.65, "Cloud infrastructure orchestration")],
    "React": [("Next.js", 0.88, "React component architecture"), ("TypeScript", 0.75, "Typed frontend engineering"), ("JavaScript", 0.85, "Browser UI logic")],
    "Next.js": [("React", 0.92, "Shared React component model"), ("TypeScript", 0.75, "Modern fullstack JS")],
    "TypeScript": [("JavaScript", 0.95, "Superset language proficiency")],
    "JavaScript": [("TypeScript", 0.85, "1-week type syntax ramp-up")],
    "AWS": [("Docker", 0.65, "Cloud container workloads"), ("CI/CD", 0.65, "Cloud automation")],
    "PyTorch": [("TensorFlow", 0.82, "Deep learning tensor graph & training"), ("Scikit-learn", 0.72, "ML experimentation")],
    "TensorFlow": [("PyTorch", 0.82, "Deep learning frameworks"), ("Scikit-learn", 0.72, "ML pipelines")],
    "NLP": [("LLM", 0.75, "Language modeling & transformers"), ("PyTorch", 0.68, "Sequence model training")],
}


def _rank_jobs_for_profile(
    db: Session,
    *,
    org_id: str,
    skills_listed: list[str],
    skills_evidenced: list[str],
    years_experience: float,
    keyword_stuffed: bool,
    stuffing_score: float,
    has_injection: bool,
) -> list[dict[str, Any]]:
    jobs = db.execute(select(Job).where(Job.org_id == org_id)).scalars().all()
    scorer = DecomposedScorer()
    matches: list[dict[str, Any]] = []
    for j in jobs:
        jd_dict = {
            "title": j.title,
            "min_years": j.min_years,
            "must_have_groups": json.loads(j.must_have_groups_json or "[]"),
            "nice_to_have": json.loads(j.nice_to_have_json or "[]"),
            "text": j.raw_text,
        }
        sc = scorer.score_candidate(
            jd=jd_dict,
            skills_listed=skills_listed,
            skills_evidenced=skills_evidenced,
            years_experience=years_experience,
            semantic_relevance=0.65,
            keyword_stuffed=keyword_stuffed,
            stuffing_score=stuffing_score,
            has_injection=has_injection,
        )
        matches.append(
            {
                "job_id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "fit_score": sc.overall_score,
                "must_have_coverage": sc.subscores.must_have_coverage,
                "missing_must_haves": sc.must_have_gaps,
            }
        )
    matches.sort(key=lambda x: (-x["fit_score"], x["job_id"]))
    return matches[:4]


class ResumeReadabilityAgent:
    """
    Public-facing ATS pre-check agent: lets applicants test how an ATS parses their PDF/DOCX
    (reading order, OCR confidence, evidenced vs. listed-only skills, stuffing risk, and best-fit open jobs)
    without storing their document when run in ephemeral mode.
    """

    name = "ResumeReadabilityAgent"

    def inspect_bytes(
        self,
        db: Session,
        *,
        filename: str,
        content: bytes,
        org_id: str,
    ) -> dict[str, Any]:
        suffix = Path(filename).suffix.lower()
        if suffix not in (".pdf", ".docx"):
            raise ValueError(f"Unsupported extension '{suffix}'. Please upload .pdf or .docx.")
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)
        try:
            parsed = parse_resume_file(tmp_path, doc_id="EPHEMERAL_CHECK")
            avg_conf = (
                sum(m.confidence for m in parsed.line_metas) / len(parsed.line_metas)
                if parsed.line_metas
                else 1.0
            )
            listed_only = sorted(set(parsed.skills_listed) - set(parsed.skills_evidenced))
            recommendations: list[str] = []
            readability_score = 100

            if parsed.is_scanned:
                readability_score -= 18
                recommendations.append(
                    f"Your PDF appears scanned (OCR used: {parsed.extractor_used}, avg confidence {avg_conf:.0%}). Export a text-selectable PDF so ATS parsers read every bullet accurately."
                )
            if parsed.file_format == "pdf_two_col":
                recommendations.append(
                    "Two-column layout detected. Our layout parser handled column order cleanly, though single-column layouts remain safest across legacy ATS tools."
                )
            if parsed.keyword_stuffed:
                readability_score -= 30
                recommendations.append(
                    f"Keyword-stuffing warning triggered (score {parsed.stuffing_score:.2f}): you listed many skills without matching bullet evidence in Experience or Summary."
                )
            if listed_only:
                readability_score -= min(20, len(listed_only) * 3)
                recommendations.append(
                    f"{len(listed_only)} skill(s) ({', '.join(listed_only[:6])}) appear only in your Skills list. Add concrete project bullets showing them in action for full ATS credit."
                )
            if parsed.has_injection:
                readability_score -= 25
                recommendations.append(
                    "Hidden or instruction-like text triggered our security quarantine filter. Remove hidden/white text or AI prompt strings."
                )
            if not recommendations:
                recommendations.append(
                    "Excellent ATS readability! Clean text layer, verified section headings, and strong skill evidence inside experience bullets."
                )

            readability_score = max(15, min(100, readability_score))
            best_jobs = _rank_jobs_for_profile(
                db,
                org_id=org_id,
                skills_listed=parsed.skills_listed,
                skills_evidenced=parsed.skills_evidenced,
                years_experience=parsed.years_experience,
                keyword_stuffed=parsed.keyword_stuffed,
                stuffing_score=parsed.stuffing_score,
                has_injection=parsed.has_injection,
            )
            return {
                "mode": "ephemeral_public_check",
                "stored": False,
                "filename": filename,
                "file_format": parsed.file_format,
                "extractor_used": parsed.extractor_used,
                "is_scanned": parsed.is_scanned,
                "pages": parsed.pages,
                "ocr_confidence": round(avg_conf, 3),
                "readability_score": readability_score,
                "years_experience": parsed.years_experience,
                "skills_evidenced": parsed.skills_evidenced,
                "skills_listed_only": listed_only,
                "keyword_stuffed": parsed.keyword_stuffed,
                "has_injection": parsed.has_injection,
                "sections_detected": sorted(list(parsed.sections.keys())),
                "recommendations": recommendations,
                "best_fit_jobs": best_jobs,
                "extracted_preview": parsed.masked_text[:1800],
            }
        finally:
            tmp_path.unlink(missing_ok=True)


class CandidateFeedbackAgent:
    """
    Public-interest coaching agent: converts verified scoring evidence and gaps
    into constructive, actionable candidate feedback and upskilling advice.
    """

    name = "CandidateFeedbackAgent"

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
        gaps = json.loads(rc.must_have_gaps_json)
        flags = json.loads(rc.flags_json)
        display_name = f"Candidate {resume.id}" if run.blind_mode else (resume.name or resume.id)

        evidenced_skills = json.loads(resume.skills_evidenced_json or "[]")
        listed_only = sorted(set(json.loads(resume.skills_listed_json or "[]")) - set(evidenced_skills))

        evidence_payload = {
            "candidate_name": display_name,
            "job_title": job.title,
            "must_have_gaps": gaps,
            "listed_only_skills": listed_only,
            "evidenced_skills": evidenced_skills[:12],
            "years_experience": resume.years_experience,
            "min_years": job.min_years,
            "is_scanned": flags.get("is_scanned", False),
            "keyword_stuffed": flags.get("keyword_stuffed", False),
        }

        def _fallback() -> dict[str, Any]:
            strengths = [c["criterion"].replace("Must-have: ", "") for c in criteria if c["status"] == "met"][:4]
            resume_improvements: list[str] = []
            skill_roadmap: list[dict[str, str]] = []

            if listed_only:
                resume_improvements.append(
                    f"Skills {', '.join(listed_only[:5])} were found in your Skills list but not demonstrated in Experience bullets. Adding measurable project bullets for them directly boosts evidenced-skill matching."
                )
            if flags.get("is_scanned"):
                resume_improvements.append(
                    "Your resume was parsed via OCR because it appears scanned. Exporting a native text PDF prevents optical recognition errors on key technologies."
                )
            if flags.get("keyword_stuffed"):
                resume_improvements.append(
                    "Reduce standalone keyword lists and tie every core technology to a real project or work accomplishment."
                )
            if not resume_improvements:
                resume_improvements.append(
                    "Your resume parsed cleanly with clear section headings and experience-backed skills."
                )

            for g in gaps[:3]:
                skill_roadmap.append(
                    {
                        "missing_area": g,
                        "action_step": f"Build or highlight a small production project using {g} and describe metrics/architecture in your experience bullets.",
                    }
                )

            alt_jobs = _rank_jobs_for_profile(
                db,
                org_id=job.org_id,
                skills_listed=json.loads(resume.skills_listed_json or "[]"),
                skills_evidenced=evidenced_skills,
                years_experience=resume.years_experience,
                keyword_stuffed=resume.keyword_stuffed,
                stuffing_score=resume.stuffing_score,
                has_injection=resume.has_injection,
            )
            alt_jobs = [aj for aj in alt_jobs if aj["job_id"] != job.id][:2]

            draft_email = (
                f"Hi {display_name},\n\n"
                f"Thank you for applying to {job.title} at {job.company}. To support transparency, here is constructive feedback from your review:\n\n"
                f"Verified Strengths: {', '.join(strengths) if strengths else 'Solid overall background'}.\n"
                f"Key Growth Areas: {', '.join(gaps) if gaps else 'Formatting & bullet evidence depth'}.\n"
                f"Resume Tip: {resume_improvements[0]}\n\n"
                f"Warm regards,\n{job.company} Talent Team"
            )

            return {
                "headline": f"Constructive Feedback & Growth Guide for {job.title}",
                "verified_strengths": strengths,
                "resume_improvements": resume_improvements,
                "skill_roadmap": skill_roadmap,
                "alternative_open_roles": alt_jobs,
                "draft_feedback_email": {
                    "requires_human_approval": True,
                    "subject": f"Application feedback & career resources — {job.title}",
                    "body": draft_email,
                },
            }

        res = LLMRouter().generate_json(
            db,
            task_name="candidate_feedback",
            system_prompt=(
                "You are an empathetic career coach helping job seekers understand ATS screening results transparently. "
                "Generate constructive, encouraging, strictly factual coaching advice from ONLY the verified payload. "
                "Return JSON: {headline, verified_strengths:[str], resume_improvements:[str], skill_roadmap:[{missing_area, action_step}], "
                "alternative_open_roles:[], draft_feedback_email:{requires_human_approval:true, subject, body}}."
            ),
            evidence_payload=evidence_payload,
            fallback_builder=_fallback,
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="candidate_feedback_generated",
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
        }


class MobilityMatcherAgent:
    """
    Identifies adjacent/transferable skills in candidates missing exact must-have keywords
    and surfaces alternative open roles to combat rigid keyword filtering.
    """

    name = "MobilityMatcherAgent"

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
        gaps = json.loads(rc.must_have_gaps_json)
        evidenced = set(json.loads(resume.skills_evidenced_json or "[]"))
        listed = set(json.loads(resume.skills_listed_json or "[]"))
        cand_skills = evidenced | listed

        bridges: list[dict[str, Any]] = []
        for gap_group in gaps:
            group_items = [x.strip() for x in gap_group.split(" OR ")]
            for target_skill in group_items:
                best_bridge = None
                for c_skill in sorted(cand_skills):
                    for adj_skill, weight, rationale in SKILL_ADJACENCY.get(c_skill, []):
                        if adj_skill.lower() == target_skill.lower():
                            if best_bridge is None or weight > best_bridge["similarity"]:
                                best_bridge = {
                                    "missing_requirement": target_skill,
                                    "transferable_skill": c_skill,
                                    "evidenced_in_experience": c_skill in evidenced,
                                    "similarity": weight,
                                    "rationale": rationale,
                                    "estimated_ramp_weeks": 2 if weight >= 0.85 else 4,
                                }
                if best_bridge:
                    bridges.append(best_bridge)

        potential_uplift = round(min(0.25, sum(b["similarity"] for b in bridges) * 0.08), 3)
        transferable_badge = len(bridges) > 0 and rc.overall_score >= 0.45

        alt_jobs = _rank_jobs_for_profile(
            db,
            org_id=job.org_id,
            skills_listed=list(listed),
            skills_evidenced=list(evidenced),
            years_experience=resume.years_experience,
            keyword_stuffed=resume.keyword_stuffed,
            stuffing_score=resume.stuffing_score,
            has_injection=resume.has_injection,
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="mobility_analyzed",
            resource_type="ranked_candidate",
            resource_id=f"{run.id}:{resume.id}",
            after_state={"bridges_found": len(bridges), "transferable_badge": transferable_badge},
        )
        db.commit()

        return {
            "candidate_id": resume.id,
            "job_id": job.id,
            "current_score": rc.overall_score,
            "transferable_badge": transferable_badge,
            "potential_uplift": potential_uplift,
            "skill_bridges": bridges,
            "alternative_roles": alt_jobs,
            "summary": (
                f"Detected {len(bridges)} transferable skill bridge(s) reducing ramp-up risk."
                if bridges
                else "No adjacent skill bridges needed or detected for current gaps."
            ),
        }


class TransparencyNoticeAgent:
    """
    Generates an EU AI Act / NYC Local Law 144 style plain-language transparency notice
    explaining automated scoring, models used, human sign-off, and right-to-erasure.
    """

    name = "TransparencyNoticeAgent"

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
        cfg = load_scoring_config()
        model_ids = json.loads(run.model_ids_used_json or "[]")
        display_name = f"Candidate {resume.id}" if run.blind_mode else (resume.name or resume.id)

        approvals = (
            db.execute(
                select(Approval)
                .where(Approval.run_id == run.id, Approval.resume_id == resume.id)
                .order_by(Approval.created_at.desc())
            )
            .scalars()
            .all()
        )
        latest_apr = approvals[0] if approvals else None

        human_oversight = (
            f"Human approval logged by {latest_apr.decided_by} ({latest_apr.status}) at {latest_apr.decided_at.isoformat()}."
            if latest_apr and latest_apr.decided_by and latest_apr.decided_at
            else (
                f"Pending mandatory human review (proposed '{latest_apr.proposed_action}' by {latest_apr.proposed_by})."
                if latest_apr
                else "No final rejection or offer has been executed; human review is structurally required prior to any adverse decision."
            )
        )

        notice_text = (
            f"ALGORITHMIC TRANSPARENCY & EXPLANATION NOTICE\n"
            f"Applicant: {display_name} ({resume.id})\n"
            f"Role Evaluated: {job.title} ({job.id}, version {job.version}) at {job.company}\n"
            f"Run Reference: {run.id} | Blind PII-Masked Mode: {'ENABLED' if run.blind_mode else 'DISABLED'}\n\n"
            f"1. How Your Application Was Evaluated\n"
            f"Your resume was compared against {len(exp.get('criteria', []))} structured job criteria using fixed rubric weights "
            f"({cfg.get('version')}): Must-Have Coverage ({int(cfg['weights']['must_have_coverage']*100)}%), "
            f"Experience Fit ({int(cfg['weights']['experience_fit']*100)}%), Semantic Relevance ({int(cfg['weights']['semantic_relevance']*100)}%), "
            f"Evidence Strength ({int(cfg['weights']['evidence_strength']*100)}%), and Nice-to-Have ({int(cfg['weights']['nice_to_have_coverage']*100)}%).\n\n"
            f"2. Models & Automation Boundaries\n"
            f"Models involved: {', '.join(model_ids) if model_ids else 'deterministic-rubric-scorer-v1'}. "
            f"Only verifiable text spans from your document are used; protected characteristics and quarantined spans are excluded.\n\n"
            f"3. Human Oversight Guarantee\n"
            f"{human_oversight}\n\n"
            f"4. Your Data Rights\n"
            f"You may contest inaccuracies, request human re-review, or exercise cross-store GDPR deletion via DELETE /api/v1/resumes/{resume.id}."
        )

        record_audit_event(
            db,
            actor=actor.username,
            actor_role=actor.role,
            action="transparency_notice_generated",
            resource_type="ranked_candidate",
            resource_id=f"{run.id}:{resume.id}",
        )
        db.commit()

        return {
            "candidate_id": resume.id,
            "run_id": run.id,
            "job_id": job.id,
            "blind_mode": run.blind_mode,
            "models_used": model_ids,
            "human_oversight_status": human_oversight,
            "erasure_endpoint": f"/api/v1/resumes/{resume.id}",
            "notice_markdown": notice_text,
        }
