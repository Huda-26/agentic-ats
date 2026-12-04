# EXPANSION MASTER GUIDE — Value-Add Modules & Agentic AI Integrations

> **Goal:** Upgrade the core Agentic ATS with pluggable multi-provider AI agents, real-time async execution, side-by-side decision support, visual PDF bounding-box provenance, and ingestion intelligence—while preserving 100% offline fallback, zero prompt-injection exposure, and full auditability.

---

## 0. NON-NEGOTIABLE ARCHITECTURE RULES
1. **Offline-First & Honest Fallbacks:** Every new AI agent supports Ollama (local), Gemini/OpenAI-compatible REST endpoints (env-configured via `ATS_LLM_PROVIDER`, `ATS_LLM_API_KEY`, `ATS_LLM_MODEL`), and a deterministic local fallback (`deterministic-template-llm-v1`). Never crash if no API key or Ollama daemon is present, and always log actual `model_id`, latency, and token/cost telemetry to `/api/v1/models`.
2. **Quarantine Boundary:** Generative agents NEVER see `quarantined_spans` or raw unsanitized text. Prompts receive only verified `clean_text` spans wrapped in `<verified_evidence_data>` delimiters.
3. **Human-in-the-Loop Unchanged:** Draft outreach emails (`RecruiterBriefAgent`) and JD suggestions (`JDAdvisorAgent`) are strictly advisory—no automated send or automated rejection/offer.
4. **Provenance & Audit:** Every advisory call records an `AuditLog` event and cites exact `span_id`s from the candidate explanation.

---

## PHASE E1 — Pluggable AI Router & 3 Purpose-Built Agents
**Modules:** `backend/app/llm/router.py`, `backend/app/agents/advisory_agents.py`, `docs/model_cards/llm_router.md`

### Deliverables
1. **`LLMRouter` (`backend/app/llm/router.py`):**
   - Config via `Settings`: `llm_provider` (`auto` | `ollama` | `openai` | `gemini` | `fallback`), `llm_model`, `llm_base_url`, `llm_api_key`.
   - Logs every call to `model_invocations` for rolling p95 latency in `GET /api/v1/models`.
2. **`InterviewerAgent`:**
   - Endpoint: `POST /api/v1/rankings/{run_id}/candidates/{resume_id}/interview-kit`
   - Generates targeted technical & behavioral interview questions probing `must_have_gaps` and `listed_only` skills, plus rubric evaluation cues citing `span_id`s.
3. **`RecruiterBriefAgent`:**
   - Endpoint: `POST /api/v1/rankings/{run_id}/candidates/{resume_id}/brief`
   - Generates a 3-section executive brief (Strengths, Risks/Gaps, Next Step) + personalized outreach email draft (never auto-sent).
4. **`JDAdvisorAgent`:**
   - Endpoint: `POST /api/v1/jobs/{job_id}/advise`
   - Audits job criteria for unrealistic experience demands, ambiguous requirements, missing skill aliases from `skills.yaml`, and exclusionary language.
5. **UI Integration:**
   - Add **AI Interview Kit & Brief** tab/section inside `ExplanationDrawer.tsx`.
   - Add **AI Criteria Advisor** button inside `/jobs`.

**Gate E1:** Unit + API integration tests pass with `fallback` and mocked provider; `/api/v1/models` reflects `llm_router` invocations; audit log records calls.

---

## PHASE E2 — Async SSE Agent Stream & Side-by-Side Candidate Comparison
**Modules:** `backend/app/api/routes.py` (SSE + Compare endpoints), `frontend/app/shortlist/page.tsx`, `frontend/components/CompareModal.tsx`

### Deliverables
1. **Live SSE Agent Progress Stream:**
   - Endpoint: `GET /api/v1/runs/{run_id}/events` (supports query `?token=` or `Authorization` header for browser streaming).
   - Polls SQLite `RankingRun` + `AgentTrace` cleanly inside async generator and emits `step` and `done` SSE events (`PLANNED -> JD_EXTRACTED -> RETRIEVED -> RANKED -> CRITIQUED -> COMPLIANCE_CHECKED -> AWAITING_HUMAN -> COMPLETED`).
   - UI (`/jobs` and `/shortlist`): Launching a ranking runs asynchronously (`sync=false`) and renders a live 6-agent stepper timeline until completion.
2. **Side-by-Side Candidate Comparison:**
   - Endpoint: `POST /api/v1/rankings/{run_id}/compare` (`resume_ids: list[str]`, 2–4 candidates).
   - Computes aligned subscore table, skill-evidence matrix (`evidenced` vs `listed_only` vs `missing`), years comparison, and pairwise rank-delta rationale.
   - UI (`/shortlist`): Multi-select checkboxes + **Compare Selected** modal.

**Gate E2:** Integration tests verify `/compare` matrix and SSE event stream from `PLANNED` to `COMPLETED`.

---

## PHASE E3 — Visual PDF Bounding-Box Viewer & Ingestion Intelligence
**Modules:** `backend/app/ingest/intelligence.py`, `backend/app/api/routes.py`, `frontend/components/ExplanationDrawer.tsx`, `frontend/app/upload/page.tsx`

### Deliverables
1. **Visual PDF Page + BBox Overlay:**
   - Endpoint: `GET /api/v1/resumes/{resume_id}/page/{page_num}` renders PDF page via PyMuPDF at 150 DPI (`image/png`) with `X-Page-Width` / `X-Page-Height` headers (in PDF points) so frontend maps `[x0, y0, x1, y1]` bboxes accurately over the image.
   - UI (`ExplanationDrawer.tsx`): Toggle between **Text View** and **Visual PDF View** with clickable bounding-box highlights for evidence spans.
2. **Ingestion Intelligence (Deduplication + Reverse Job Match):**
   - Endpoint: `GET /api/v1/resumes/{resume_id}/intelligence`
   - **Duplicate / Re-Applicant Detection:** Matches normalized email/phone + dense embedding cosine similarity (`>= 0.92`) against existing corpus.
   - **Reverse Job Match:** Scores the candidate across all active jobs and returns the top-3 best-fit roles with must-have coverage %.
   - UI (`/upload`): Shows **Potential Duplicates** warning badge & **Best-Fit Open Jobs** cards in the Talent Pool detail panel.

**Gate E3:** Full pytest suite + Next.js production build + live Chrome E2E verification across all new endpoints and UI controls with 0 console errors.
