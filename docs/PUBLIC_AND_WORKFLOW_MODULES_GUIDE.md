# TalentOS Agentic ATS — Public-Benefit & Full-Workflow Expansion Guide

This blueprint specifies the architecture, database schema, AI agents, REST APIs, and frontend workspaces added to expand TalentOS from an employer ranking tool into an **end-to-end, public-benefit, ethically audited Agentic ATS**.

---

## 1. Architecture Summary

| Layer | Module / File | Responsibility |
|---|---|---|
| **Database** | `backend/app/db/models.py` | 5 new tables: `CandidatePipeline`, `InterviewFeedback`, `EmailOutbox`, `HumanQrel`, `FairnessAuditRecord` |
| **Workflow & Search Agents** | `backend/app/agents/workflow_agents.py` | `TalentSearchAgent` (NL talent search) & `FairnessAuditAgent` (blind vs. standard parity check) |
| **Public-Benefit Agents** | `backend/app/agents/public_agents.py` | `ResumeReadabilityAgent`, `CandidateFeedbackAgent`, `MobilityMatcherAgent`, `TransparencyNoticeAgent` |
| **JD Clarity Extension** | `backend/app/agents/advisory_agents.py` | Upgrades `JDAdvisorAgent` with pay-band clarity, unicorn-scope audit, and `fairness_score` (0–100) |
| **Comms & Webhook Adapter** | `backend/app/comms/service.py` | Human-approved email outbox queue, offline preview + optional SMTP (`ATS_SMTP_HOST`) + webhook (`ATS_WEBHOOK_URL`) |
| **Evaluation Extension** | `backend/app/eval/` & routes | Live Human QREL grading (`0–3`) and real-time `nDCG@10` / `Recall@50` / `MRR` metrics |
| **FastAPI Routes** | `backend/app/api/routes.py` | 15+ new REST endpoints covering pipeline, scorecards, simulator, search, fairness, candidate portal, outbox, and QRELs |
| **Frontend Workspaces** | `frontend/app/*` & `frontend/components/*` | `/pipeline` Kanban board, `/candidate-portal` Public Self-Check, What-If Simulator on `/shortlist`, Outbox tab on `/approvals`, NL Search in `⌘K` & `/upload`, Scorecard + Feedback/Notice + QREL grader in `ExplanationDrawer` |

---

## 2. Step-by-Step Build Sequence

### Phase A — Database Tables & Comms Adapter
1. Add `CandidatePipeline`, `InterviewFeedback`, `EmailOutbox`, `HumanQrel`, and `FairnessAuditRecord` to `backend/app/db/models.py`. (`init_db()` creates them non-destructively via `Base.metadata.create_all`.)
2. Add optional `smtp_host`, `smtp_port`, `smtp_user`, `smtp_password`, `webhook_url` settings to `backend/app/core/config.py`.
3. Create `backend/app/comms/service.py` implementing human-approved `EmailOutbox` queueing, SMTP dispatch (with safe local-outbox fallback when unconfigured), and optional webhook POST notifications (`httpx`).

### Phase B — Public-Benefit Agents & Workflow Agents
4. Create `backend/app/agents/public_agents.py`:
   - **`ResumeReadabilityAgent`**: Ephemeral or stored ATS parse inspection (`parse_resume_file`), checking extractor method, two-column/OCR quality, evidenced vs. listed skill ratio, stuffing risk, and best-fit open jobs.
   - **`CandidateFeedbackAgent`**: Generates constructive coaching feedback + upskilling plan grounded in verified `criteria` spans and queues optional email draft with `requires_human_approval=True`.
   - **`MobilityMatcherAgent`**: Uses a curated skill-adjacency graph (`FastAPI ↔ Django ↔ Flask`, `PostgreSQL ↔ MySQL ↔ SQL`, `Docker ↔ Kubernetes`, `React ↔ Next.js`, etc.) over `skills.yaml` to detect transferable matches on capped candidates and cross-match alternative open roles.
   - **`TransparencyNoticeAgent`**: Produces an EU AI Act / NYC Local Law 144 plain-language algorithmic notice listing evaluated criteria, registered models, blind-mode status, human `Approval` sign-off, and GDPR erasure instructions.
5. Create `backend/app/agents/workflow_agents.py`:
   - **`TalentSearchAgent`**: Parses natural-language queries via `LLMRouter` + deterministic regex parser fallback into skill/years/safety filters and executes BM25 + Dense RRF search.
   - **`FairnessAuditAgent`**: Compares `blind_mode=True` vs. `blind_mode=False` rankings on the same `Job`, computing Spearman rank correlation ($\rho$), Kendall's $\tau$, top-10 overlap, and rank-shift alerts ($\ge 5$ positions).
6. Extend `JDAdvisorAgent` in `backend/app/agents/advisory_agents.py` (`JobClarityAgent` checks): salary transparency check, multi-domain "unicorn JD" scope check, and `fairness_score` (0–100) + `verified_fair_badge`.

### Phase C — FastAPI Endpoints
7. Add endpoints in `backend/app/api/routes.py`:
   - Pipeline & Scorecards: `GET /pipeline`, `POST /pipeline/move`, `POST /rankings/{run_id}/candidates/{resume_id}/scorecard`, `GET /resumes/{resume_id}/scorecards`
   - Simulator & NL Search: `POST /rankings/{run_id}/simulate`, `POST /resumes/search`
   - Public-Benefit Agents: `POST /candidate-portal/readability` (file upload or `resume_id`, ephemeral mode supported), `POST /rankings/{run_id}/candidates/{resume_id}/feedback`, `POST /rankings/{run_id}/candidates/{resume_id}/mobility`, `POST /rankings/{run_id}/candidates/{resume_id}/transparency-notice`
   - Fairness Audit: `POST /jobs/{job_id}/fairness-audit`, `GET /jobs/{job_id}/fairness-audits`
   - Comms Outbox: `GET /outbox`, `POST /outbox/queue`, `POST /outbox/{id}/dispatch`
   - Human QREL Eval: `POST /eval/qrels`, `GET /eval/qrels`

### Phase D — Frontend UX & New Workspaces
8. Update `frontend/lib/api.ts`, `frontend/components/AppShell.tsx`, and `frontend/components/CommandPalette.tsx` (NL Search integration).
9. Create `frontend/app/pipeline/page.tsx` (Kanban Pipeline Board + Scorecard viewer) and `frontend/app/candidate-portal/page.tsx` (Public Resume Readability Pre-Check, Transferable Role Finder & Transparency Portal).
10. Upgrade:
    - `frontend/app/shortlist/page.tsx` (What-If Criteria & Weight Simulator panel + Send to Pipeline action)
    - `frontend/components/ExplanationDrawer.tsx` (`Mobility & Coach` tab, `Transparency & Notice` + Queue Outreach, `Scorecard` tab, Human QREL `Relevant / Poor Fit` rating buttons)
    - `frontend/app/approvals/page.tsx` (`Comms Outbox` tab to approve & dispatch drafts)
    - `frontend/app/jobs/page.tsx` (`Fairness & Clarity Score` badge + `FairnessAuditAgent` Blind-vs-Standard check)
    - `frontend/app/upload/page.tsx` (Natural-Language `TalentSearchAgent` mode)
    - `frontend/app/models/page.tsx` (Live Human QREL `nDCG@10` / `Recall@50` panel)

### Phase E — Automated Verification
11. Add pytest integration tests covering all new agents, fairness drift checks, outbox dispatch, pipeline HITL guards, what-if simulation, NL search, and QRELs (`pytest backend/tests -v`).
12. Build Next.js (`npm.cmd run build`) and run headless Chrome verification + screenshots across every new page and tab with 0 console errors.
