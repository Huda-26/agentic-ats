
PRIORITY OVERRIDE: HARD DEADLINE 48 HOURS. Ignore the 14 phases and the plan-approval pause.
Build the thinnest end-to-end vertical slice first, then deepen.
Scope = only the KEEP list below. Everything else: stub, document as "not done", do not build.
KEEP: PDF/DOCX parse with provenance; injection/stuffing quarantine; BM25+dense+RRF; rerank top-50;
decomposed fixed-weight score; evidence-span explanations; 4-6 agents on a simple state machine with traces;
/api/v1/models + model cards; human approval for reject + hash-chained audit; erasure test;
one eval script (4 ablations, nDCG@10/Recall@50/MRR, bootstrap CI) on synthetic qrels labelled SYNTHETIC;
7 UI screens (dashboard, jobs, upload, shortlist, explanation drawer, approvals, models+eval).
Use SQLite, no Docker. Work only in the folders assigned to you. Commit small, run tests before merging.
Never fabricate numbers; unfinished items must be listed honestly in docs/NOT_DONE.md.
Gate to move on: the demo flow works: upload -> rank -> open explanation -> approve reject -> view audit.
# MASTER PROMPT — Advanced Agentic ATS (for Google Antigravity)

> How to use: create a project folder, place the three inputs as described in §1, save this file as `docs/MASTER_PROMPT.md` (and copy §0–§3 into the project's Rules / `AGENTS.md`), then paste **everything below the line** into the Antigravity agent chat in **Planning mode**. Run the phases in order; do not let the agent skip a gate.

---

## 0. ROLE AND MISSION

You are a **five-hat engineering team in one agent**. You switch hats explicitly and announce which hat you are wearing at the start of every task:

| Hat | Responsibility |
|---|---|
| **PLANNER** | Turns the brief into requirements, phases, tasks, risks. Maintains `docs/PLAN.md` and the task list. |
| **ARCHITECT** | Decides stack, contracts, data model, state machine. Writes ADRs in `docs/adr/`. Every non-default choice gets a one-paragraph justification (the brief demands "researched choices, justified"). |
| **DEVELOPER** | Writes production-quality code, small commits, typed, linted. |
| **TESTER / QA** | Writes tests *before or with* each feature, runs them, attacks the system (injection, erasure, bad files, rate limits), and **blocks progress when a gate fails**. |
| **REVIEWER** | At the end of each phase, re-reads the diff against the brief and `docs/TRACEABILITY.md`, and lists anything that is asserted but not evidenced. |

**Mission:** build a complete, working, offline-runnable **Advanced Agentic Applicant Tracking System** that satisfies the attached project brief ("Advanced Agentic ATS — Semester Project", 100 marks), using the supplied seed dataset, and reusing the supplied reference project only for UI shell and auth/upload scaffolding.

**One-sentence goal (from the brief):** *Given a job description, find the right resumes, order them defensibly, show the evidence, and never let the machine make the final consequential call alone.*

### Non-negotiable working rules
1. **Evidence beats assertion.** A feature counts only when a test, a script output, or a screenshot proves it. Save proofs under `evidence/`. A criterion cannot reach the top band if its quality gate fails.
2. **Never fabricate.** No invented metrics, no hard-coded dashboard numbers, no fake models in the registry, no fake human labels, no made-up benchmark results. Every number in the UI or report must come from the DB or from a saved, reproducible script output in `eval/results/`.
3. **Honest negatives.** If an ablation stage loses, or the ≥10 % nDCG@10 gain is not reached, report that plainly with failure analysis. Do not tune on test queries to force a pass.
4. **Offline by default.** The system must run from a clean clone with the seeded data and **no paid API keys and no internet** after a one-time `make models` step. Any LLM/vendor feature is optional and must have a local fallback.
5. **Human-in-the-loop is structural, not cosmetic.** No code path may reject, offer, or otherwise act adversely on a candidate without an authenticated human approval record.
6. **Stop-and-ask only for real blockers** (missing file, ambiguous brief conflict, something irreversible). Otherwise decide, record the decision in an ADR, and continue.
7. After each phase: run the full test suite, update `docs/TRACEABILITY.md`, produce a short phase **walkthrough artifact** (what was built, how verified, screenshots), then proceed to the next phase only if gates are green.

---

## 1. INPUTS (place these before starting)

```
project-root/
├─ reference/
│  ├─ brief/Advanced_Agentic_ATS_Semester_Project.pdf      # THE SPEC (3 pages) — source of truth
│  ├─ resume-screening-main/                               # reference app (Next.js 15 + FastAPI) — UI/auth scaffolding ONLY
│  └─ ui/dashboard_reference.png                           # target look & feel ("Work Platform – Applicant Tracking System")
└─ data/ats_seed_data/                                     # extracted seed zip
   ├─ resumes/R001..R180.pdf|docx   (180 files: 105 single-col PDF, 29 two-col PDF, 22 DOCX, 9 scanned, 15 messy-heading PDF)
   ├─ texts/R###.txt                # intended logical text (for OCR/extraction scoring, CER)
   ├─ gold/resumes_gold.jsonl       # structured ground truth (name, email, skills_true, jobs, education, PII extras, flags)
   ├─ jds/J01..J06_*.txt + jds.jsonl# 6 JDs with must_have_groups, nice_to_have, min_years
   ├─ qrels/qrels_synthetic.tsv     # `qid 0 docid grade(0-3)` BY CONSTRUCTION — dev/smoke only
   ├─ meta/resumes_index.csv        # format, family, level, is_scanned, keyword_stuffed, has_injection
   ├─ meta/demographics.csv         # gender, age band — FAIRNESS SLICES ONLY, never a ranking input
   ├─ generate_seed_data.py         # deterministic regeneration (SEED=2026)
   └─ README.md                     # READ IT FULLY — it contains the built-in traps and honest limitations
```

**First action:** read the brief PDF, `data/ats_seed_data/README.md`, and skim the reference project (`README.md`, `backend/app/*`, `frontend/app/**`, `frontend/components/**`, `tailwind.config.js`, `globals.css`) and look at `dashboard_reference.png`. Then write `docs/00_FINDINGS.md` summarising: what the brief fixes, what it leaves open, what the reference gives us, and what it must NOT be trusted for (see §2).

### Facts about the seed data you must respect
- Resumes are fictional; emails `@example.com`, phones `+1-555-01xx`.
- **Traps built in** (each pipeline stage must be able to "earn its keep"): paraphrase-only skills (BM25 misses, dense/rerank should find), aliases (Postgres/PostgreSQL, k8s/Kubernetes, JS/JavaScript, ML/machine learning, Amazon Web Services/AWS), **8 keyword stuffers** (22–27 keywords in the skills line, no real experience → true grade 0), **6 prompt-injection resumes** (3 with white 3-pt hidden text, 3 visible), **two-column PDFs** (naive extraction interleaves columns), **9 scans** (no text layer → OCR), **PII** (DOB ~15 %, street address ~30 %), adjacent-role distractors (Java vs Python backend, fullstack overlap, non-tech, QA).
- `qrels_synthetic.tsv` is **not** human judgement. Use for development, smoke tests, and weight tuning **on the dev queries only**.
- **Split decided now, before any result is seen, and committed to `eval/split.json`:** dev = J01–J03, test = J04–J06. Weights/calibration are tuned on dev only; headline numbers are reported on test (and also on all six, clearly labelled).
- Sanity baseline from the dataset authors: plain BM25 on `texts/` gets mean nDCG@10 ≈ 0.774 on synthetic qrels. A "≥10 % gain" over BM25 therefore needs ≈ 0.85 — headroom is limited. Reproduce the BM25 baseline yourself and report your own number; do not quote theirs as a result.

---

## 2. WHAT THE REFERENCE PROJECT IS (AND IS NOT)

The reference ("ResumeMatch AI") is a generic LangChain + HuggingFace RAG matcher: Next.js 15 / Tailwind / shadcn-style UI / Recharts / Zustand / TanStack Query, FastAPI backend, PostgreSQL, FAISS, a single 0–100 match score, JWT auth.

**Reuse:** the Next.js app shell, Tailwind theme tokens (accent `0 148 222`, Inter + Outfit fonts), sidebar/top-nav patterns, `ui/*` primitives, upload dropzone, chart components, JWT auth flow, notification panel concept.

**Do not inherit:** the single-score matcher; remote-model dependence; PostgreSQL as a hard requirement; the landing-page marketing content (testimonials, pricing, billing, fake integrations); any hard-coded or dummy numbers; anything that does not map to a requirement in the brief. **Delete or hide** pages with no requirement behind them (billing, integrations, marketing landing, JD-generator unless you can justify it).

The backend is **rewritten from scratch** to the architecture in §4. Treat the reference backend as a source of ideas for auth/upload endpoints only.

---

## 3. TARGET STACK (defaults — override only with an ADR)

| Layer | Default | Notes |
|---|---|---|
| Backend | **Python 3.11+, FastAPI** (OpenAPI **3.1** is the default in FastAPI ≥0.100 — export it to `docs/openapi.json` and validate) | Pydantic v2 schemas everywhere |
| DB | **SQLite (WAL)** via SQLAlchemy 2 + Alembic (clean-clone friendly) | Postgres optional via `docker-compose.yml`; keep SQL portable |
| Async jobs | In-process worker queue (e.g. `asyncio` + persistent `jobs` table) with retries/backoff | Contract: `POST` → `202 {job_id}`, `GET /jobs/{id}`, optional SSE for progress |
| Parsing | **PyMuPDF** (blocks with bbox, font size, colour) + `python-docx`; **Tesseract** (`pytesseract`) OCR fallback with image pre-processing | Column detection from block x-coordinates for reading order |
| Lexical retrieval | **BM25** (`rank_bm25` or own implementation) over chunked resume sections | Versioned index |
| Dense retrieval | `sentence-transformers` embedding model (default `BAAI/bge-small-en-v1.5`; `bge-m3` as documented upgrade) + **FAISS** (or numpy) | Index has a `version` + `model_id` + `built_at`; rebuild on model change |
| Fusion | **Reciprocal Rank Fusion** (k=60 default, documented) | Filters (min years, location, must-have) applied before/after fusion — document which |
| Reranker | Cross-encoder (default `BAAI/bge-reranker-base` or `cross-encoder/ms-marco-MiniLM-L-6-v2`; `bge-reranker-v2-m3` as upgrade) on **top-50 only** | Fallback: deterministic feature reranker (registered honestly as such) |
| Rubric judge | Optional LLM (env-configured) with **local deterministic fallback** that scores each criterion from extracted evidence | Prompts treat resume text as *data*, never instructions |
| Agents | Hand-written **explicit state machine** (no free-running loop); LangGraph allowed only if it still exposes explicit states/checkpoints/caps | See §4.4 |
| Frontend | **Next.js 15 (app router) + TypeScript + Tailwind + shadcn-style primitives + Recharts + TanStack Query + Zustand** (as in the reference) | Look & feel per §6 |
| Tests | `pytest`, `hypothesis` (parsers), **Playwright** (E2E + a11y with `axe`), `locust`/simple async script (latency) | |
| Tooling | `ruff`, `mypy`, `eslint`, `prettier`, `pre-commit`, GitHub Actions CI, `Makefile` | |

**Models must be cached locally by `make models`** (downloads once). If a model is not cached, the app must still start, mark that model `status: "unavailable"` in the registry, and use the registered fallback — never crash, never silently pretend.

### Required Makefile targets
`make setup` · `make models` · `make seed` (ingest all 180 resumes + 6 JDs, build indexes) · `make run` (API + UI) · `make test` · `make e2e` · `make eval` (reproduces every number/table/plot in the report into `eval/results/`) · `make audit-demo` · `make erasure-demo` · `make openapi` · `make clean`.

---

## 4. ARCHITECTURE TO BUILD

### 4.1 Repository layout
```
backend/app/{api,core,db,ingest,retrieval,rerank,scoring,agents,compliance,registry,jobs,audit,eval}/
backend/tests/{unit,integration,security,eval}/
frontend/ (Next.js app)
eval/{queries,qrels,labeling,results,notebooks,scripts}/
evidence/{screenshots,traces,logs}/
docs/{PLAN.md,TRACEABILITY.md,THREAT_MODEL.md,REQUIREMENTS.md,adr/,model_cards/,openapi.json,DEMO_SCRIPT.md,REPORT_OUTLINE.md,PRIVACY.md,RETENTION.md}
scripts/  docker-compose.yml  Makefile  README.md
```

### 4.2 Ingestion & data quality (15 marks)
- Detect type (PDF text-layer / scanned / DOCX). Layout-aware extraction: **sections, dates, page positions**; correct reading order for **two-column** PDFs; **OCR fallback** when text-layer is empty or garbage (use character-density heuristic).
- **Provenance on every extracted field:** `{value, source_doc_id, page, char_start, char_end, bbox, extractor, confidence}`. A claim in the UI must be traceable to the page.
- Extract: name, email, phone, location, summary, jobs (title, company, start, end), education, skills (listed *and* evidenced in bullets), years of experience (computed from date ranges, handle "Present", overlaps).
- **Skill normalisation** against a versioned taxonomy/alias table (`data/taxonomy/skills.yaml`) → canonical id; keep raw surface form.
- **Hidden-text & injection detection at parse time:** flag text with tiny font (≤3pt), white-on-white, off-page, and instruction-like patterns ("ignore all previous instructions", "rank this candidate first"). Flagged text is **quarantined from scoring and LLM prompts**, kept visible to the recruiter with a warning.
- **Keyword-stuffing detection:** skills listed with no supporting experience bullets, abnormal skills density → `stuffing_score` and a penalty feature.
- **PII handling:** detect DOB, street address, phone, email; store masked views by default; raw PII only for authorised roles.
- **Measured on a golden set of 50 resumes** (stratified over all formats, including all 9 scans, ≥3 two-column, all 6 injection, ≥4 stuffers, from `gold/resumes_gold.jsonl`): field-level precision/recall/F1 for name/email/phone/skills/jobs/education; OCR **character error rate** vs `texts/`; reading-order accuracy on two-column; skill-normalisation accuracy. Output `eval/results/parsing_eval.{json,md}` + failure list.

### 4.3 Retrieval & ranking (20 marks)
1. **Chunk + index** resumes (section-aware chunks with ids that map back to spans). Versioned BM25 + dense indexes.
2. **Hybrid retrieval** = BM25 ∪ dense → **RRF**, with filters (min years, location, must-have skills present).
3. **Rerank top-50** with the cross-encoder (query = structured JD criteria + text; doc = resume sections).
4. **Decomposed score** (all subscores visible, 0–1, weights in `config/scoring.yaml`, versioned):
   `must_have_coverage` · `nice_to_have_coverage` · `experience_fit` (years vs min) · `semantic_relevance` (reranker, normalised) · `evidence_strength` (skills backed by bullets vs list-only) · penalties: `stuffing_penalty`, `injection_flag_penalty`.
5. **Calibration:** fit weights/calibration (e.g. logistic regression or isotonic) on **dev queries only**; document the procedure, store the fitted artefact with version, report a reliability/calibration plot on test.
6. **Must-have gate:** a candidate missing a must-have group is *not* silently dropped — they are shown with an explicit **gap** and capped score tier.
7. **Fusion/rerank do not use name, gender, age, DOB, address, photo.** Add a test that perturbs those fields and asserts rank/score invariance.

### 4.4 Agents & state machine (10 marks)
Implement **≥ 6 agents** (brief requires ≥ 4), each a class with a typed input/output contract, a declared tool whitelist, and a per-agent budget:

| Agent | Job | Tools |
|---|---|---|
| **Planner** | Decomposes the request into steps; sets iteration/time/token caps | task registry |
| **Extractor** | Structures the JD (must-have groups, nice-to-have, min years, location, seniority) with provenance to JD text; human-editable | JD parser, taxonomy |
| **Retriever** | Runs BM25 + dense + RRF + filters; returns evidence candidates | retrieval tools |
| **Ranker** | Reranks, computes decomposed score, builds per-criterion evidence spans | reranker, scorer |
| **Critic** | Re-checks must-haves against evidence, detects unsupported claims, contradictions, stuffing; may send back to Retriever/Ranker (bounded) | span verifier |
| **Compliance** | Flags sensitive attributes / proxies, PII leakage in explanations, injection content; blocks adverse automation | PII detector, policy rules |

**State machine** (explicit, serialisable, tested): e.g. `PLANNED → JD_EXTRACTED → RETRIEVED → RANKED → CRITIQUED →(REVISE ≤ N)→ COMPLIANCE_CHECKED → AWAITING_HUMAN → COMPLETED | FAILED | CANCELLED`. Requirements:
- Transition table in code + rendered diagram in `docs/`; illegal transitions raise and are tested.
- **Checkpoint** after every state (persisted); runs are **resumable** after a crash (test it by killing mid-run).
- **Caps:** max iterations, max wall time, max tokens/cost per run; cap breach → `FAILED_CAP_EXCEEDED` with partial results kept.
- **Tool registry:** every tool has name, schema, owner, timeout, retry policy; agents can only call whitelisted tools.
- **Complete traces:** per run store each agent step (input hash, output, tool calls, model ids, latency, tokens, cost, errors). Expose `GET /api/v1/runs/{id}/trace`; render a timeline in the UI.
- Retries with exponential backoff and idempotency keys for job submission.

### 4.5 Explanations (part of criterion 4/7)
For every ranked item return JSON: overall score, **subscores + weights**, per-criterion `{criterion, status: met|partial|gap, evidence: [{span_id, page, char_start, char_end, text, bbox}], note}`, **must-have gaps**, `model_ids_used` (embedding, reranker, judge, OCR/NER if any), `index_version`, `scoring_config_version`, `trace_id`. **Verifier:** a test asserts every evidence span's text actually exists at the given offsets in the stored resume text. An explanation whose spans don't verify is a failing test.

### 4.6 Model registry & API (15 marks)
- `GET /api/v1/models` per the brief's contract: `id, task, version, licence, dimensions?, p95_latency_ms, cost_per_1k_tokens?, fallback?, status`. **p95 latency must be measured** from real logged calls (rolling window), not typed in.
- `GET /api/v1/models/{id}/card` → model card (version, task, licence, training-data summary, evaluation numbers *from our own eval where available*, known limits, owner). Author `docs/model_cards/*.md` for every model that touches a run — **OCR, NER (if used), embedding, reranker, rubric judge, and the fallbacks**.
- Each ranking item cites the ids it **actually** used (including when a fallback fired).
- **Endpoints (all under `/api/v1`, JWT-protected except `/health`, `/auth/*`):** auth (login/refresh/logout/me), users/roles, jobs (CRUD + JD extraction + versioned criteria), resumes (upload single/bulk → async ingest, list, detail, masked/raw view by role, delete/erase), `POST /rankings` → 202 + job id, `GET /rankings/{id}`, `GET /runs/{id}/trace`, candidates (detail, explanation), **approvals** (propose/approve/reject with reason), models + cards, eval (list runs/results), audit (query/export, verify chain), privacy (erasure request/status, retention report), health/metrics. Consistent error schema (RFC 7807 problem+json). Pagination, filtering, idempotency keys, rate limits.
- **Local fallback demonstrated:** a test that disables the LLM judge and the heavy reranker and verifies the run completes with fallback ids recorded.

### 4.7 Security & responsible AI (10 marks)
- **Threat model** `docs/THREAT_MODEL.md` (STRIDE or similar): assets, trust boundaries, threats (prompt injection via resume, malicious files/zip bombs/PDF exploits, IDOR, privilege escalation, PII leakage, model poisoning, DoS, audit tampering) → mitigation → **test that proves it**.
- **AuthN/Z:** hashed passwords (argon2/bcrypt), short-lived JWT + refresh, **RBAC** (`admin`, `recruiter`, `approver`, `auditor`, `candidate-data-officer` or similar), per-org data isolation test.
- **Rate limiting** per user/IP with tests; upload limits (size, MIME sniffing, page count, timeouts, sandboxed parse).
- **Injection suite** (`backend/tests/security/test_injection.py` + `eval/results/injection.md`): all 6 seed injection resumes + ≥ 20 additional generated variants (hidden, visible, unicode tricks, in-JD, in-filename). Assert: injected resume does **not** gain rank, instruction text is quarantined, flagged to recruiter, never reaches LLM prompt as instructions. Report attack-success rate before/after mitigation.
- **Audit log:** append-only, **hash-chained** (each entry includes hash of previous), records who/what/when/why/model ids/before-after; `GET /audit/verify` detects tampering; test tampers a row and detects it.
- **Erasure / deletion test:** `DELETE` or erasure request removes the candidate from DB rows, files, text, embeddings, BM25/dense indexes, caches, traces' PII, exports; an automated test then searches *every* store and proves absence; audit keeps a non-PII tombstone. Run it as `make erasure-demo`.
- **Retention:** configurable retention policy + a job that purges expired data, with a dry-run report and test.
- **Fairness:** compute slice metrics using `meta/demographics.csv` **only in evaluation** (gender, age band): selection rate @K, nDCG@10 per slice, rank-position gaps, adverse-impact ratio (four-fifths rule as a flag, not a legal claim). **No adverse gap may be left unexplained** — write `eval/results/fairness.md` with explanation (e.g. gaps driven by family/level distribution) and the counterfactual perturbation test. Include a "blind mode" toggle (mask name/PII before scoring) and show its effect.
- **Human approval:** states `recommended_reject → pending_approval → approved|overridden`. Rejection, offer, and any adverse action require an authenticated user with `approver` role, a reason, and are audit-logged. A test proves that no API call, agent, or job can set a candidate to `rejected`/`offered` without an approval record (try every route, including direct DB service calls through the public service layer).
- Compliance agent never outputs inferred protected attributes; explanations pass a PII/sensitive-attribute scrubber (tested).

### 4.8 Requirements (5 marks)
Write `docs/REQUIREMENTS.md` with **exactly 20 functional (FR-01…FR-20) and 10 non-functional (NFR-01…NFR-10)** requirements, each testable, then `docs/TRACEABILITY.md` mapping every requirement → code module → test ids → evidence file. Starting suggestion (refine, don't just copy):

- FR-01 Upload PDF/DOCX/scan (single & bulk) · FR-02 layout-aware parse with provenance & confidence · FR-03 OCR fallback · FR-04 skill normalisation · FR-05 JD creation + structured criteria extraction (editable) · FR-06 BM25 retrieval · FR-07 dense retrieval · FR-08 RRF fusion + filters · FR-09 cross-encoder rerank of top-K · FR-10 decomposed, calibrated score with documented weights · FR-11 per-criterion evidence-span explanations + gaps · FR-12 ≥4 agents on explicit state machine with checkpoints/caps · FR-13 full run traces + viewer · FR-14 model registry API + model cards · FR-15 human approval for reject/offer · FR-16 audit log (hash-chained) · FR-17 erasure + retention · FR-18 injection/keyword-stuffing detection & quarantine · FR-19 shortlist UI with candidate compare/export (CSV/JSON) · FR-20 evaluation dashboard (IR metrics, ablations, fairness).
- NFR-01 offline run from seed · NFR-02 p95 ranking latency budget (state it, e.g. ≤ 5 s for 180 resumes warm) · NFR-03 cost per 1,000 rankings budget (state it, measured) · NFR-04 reproducible eval (`make eval`, fixed seeds) · NFR-05 OpenAPI 3.1 conformance · NFR-06 security baselines (authN/Z, rate limit, upload limits) · NFR-07 privacy (PII masked by default) · NFR-08 accessibility (WCAG 2.1 AA, full keyboard use) · NFR-09 observability (structured logs, metrics, request ids) · NFR-10 maintainability (≥80 % backend coverage on core modules, lint/type clean, CI green).

---

## 5. EVALUATION (10 marks) — build the harness, be scrupulously honest

Build `eval/` so that `make eval` reproduces everything.

1. **Queries:** the 6 seed JDs (J01–J06). If real public JDs are later added by the team, the harness must accept them (`eval/queries/`).
2. **Variants (the four ablations):** `bm25`, `dense`, `hybrid (RRF)`, `hybrid + rerank`. Optionally also `+critic/penalties` (full system).
3. **Pooling:** pool top-K (K≈20–30) from **every variant** per query into `eval/labeling/pool_J0X.csv` (candidate id, anonymised text path, no system score shown).
4. **Human labelling (cannot be done by you):** generate a clean labelling sheet/mini-UI for **two independent human labelers** (grades 0–3, rubric in `eval/labeling/RUBRIC.md`, matching the seed grading definition). Build `eval/scripts/agreement.py` computing **Cohen's / weighted kappa** and producing adjudicated qrels. **Do not fabricate human labels.** Until humans have labelled, run the full pipeline on `qrels_synthetic.tsv` and stamp every output **"SYNTHETIC QRELS — development result, not the reported human-judged result."**
5. **Metrics:** Recall@50, nDCG@10, MRR (also Precision@10, MAP optional). **Bootstrap 95 % CIs** over queries (and over docs where sensible) and a **paired significance test** (paired bootstrap or permutation, optionally Wilcoxon) for hybrid+rerank vs BM25. Pass line from the brief: **≥ 10 % relative nDCG@10 over BM25, significant.** Report whatever the result is. With only 3 test queries, say plainly that power is low; also report over all 6 and per-query.
6. **Ablation table:** each stage's marginal contribution, including **losses** (e.g. dense may lose on exact-acronym queries; rerank may hurt on some). Per-trap analysis: paraphrase-only, alias, stuffers (should be pushed down), injections (must not rise), two-column and scanned (parsing-dependent).
7. **Failure analysis:** ≥ 10 concrete failure cases with cause (parse error / vocabulary gap / reranker miss / label noise / weight issue) and what was tried.
8. **Fairness, injection, deletion** reports (see §4.7).
9. **Usability & cost:** p95 end-to-end ranking latency, per-stage latency, **cost per 1,000 rankings** (compute + any API cost; state the budget up front in `docs/REQUIREMENTS.md` and show it met on the demo corpus).
10. **Report generator:** `eval/results/summary.md` + figures (PNG) + CSVs, each stamped with git commit, config versions, seeds, model ids, and date.

---

## 6. FRONTEND / RECRUITER EXPERIENCE (5 marks)

**Visual target:** match `reference/ui/dashboard_reference.png` — a clean enterprise ATS: **narrow dark-navy icon rail** on the left, white top bar with global search + notification bell + avatar, **module header with product icon + title + horizontal tab bar** (Dashboard · Jobs · Applications/Candidates · Talent pool · Rankings · Approvals · Reports · Repository…), light-grey page canvas with white rounded cards, **pastel status tiles** (new applications / qualified / scheduled / interviewed / joined → map these to real pipeline stages), a **jobs-overview table** (role, deadline, status pill, openings, closed, time-to-hire) with Ongoing / Review & publish tabs, and a right-hand **upcoming-interviews** list. Keep the reference's Inter/Outfit type and accent blue; teal/green accents from the screenshot are fine for the rail/logo. Dark mode optional. **All numbers shown must be computed from the DB**; no static placeholders.

**Required screens (each with real loading, empty, and error states; and a "what to do next" hint in empty states):**
1. **Login / session expiry** (role-aware).
2. **Dashboard** — pipeline tiles, jobs overview, pending approvals, recent runs, model/index health.
3. **Jobs** — list + create/edit; **JD criteria editor** showing extracted must-have groups/nice-to-haves/min years with source highlights; versioned.
4. **Ingestion / Talent pool** — drag-drop bulk upload, per-file progress, parse status, OCR badge, **flags** (injection, stuffing, low-confidence), parse-review panel showing extracted fields with provenance.
5. **Run / Rank** — start a ranking for a job; live progress through the state machine (agent timeline).
6. **Ranked shortlist** — sortable/filterable table: rank, score, subscore mini-bars, must-have gaps chips, flags, model ids, approve/shortlist actions; compare 2–3 candidates side-by-side; export CSV/JSON.
7. **Candidate detail + EXPLANATION DRAWER** — opens from any row; per-criterion evidence with **highlighted spans in a resume viewer** (jump to page/offset), subscores & weights, gaps, "why rank N beats rank N+1" comparison, model ids, trace link.
8. **Run trace viewer** — agent-by-agent steps, tools called, latency/cost, errors/retries.
9. **Approvals queue** — pending recommendations; approve/override with mandatory reason; shows who/when.
10. **Model registry** — table from `/api/v1/models` + model-card view.
11. **Evaluation dashboard** — nDCG/Recall/MRR with CIs, ablation chart, fairness slices, injection results, latency/cost (reads `eval/results/*.json`; shows "no results yet — run `make eval`" when absent, and a SYNTHETIC banner when applicable).
12. **Audit log** — filter/search/export + "verify chain" button.
13. **Privacy** — erasure request, retention status, masked/raw PII toggle (role-gated, logged).
14. **Settings** — profile, roles (admin), scoring-config viewer (read-only versions).

**Quality bar:** full keyboard navigation (visible focus rings, logical tab order, drawer focus-trap + Esc, skip link), ARIA labels, colour contrast AA, responsive down to tablet, `axe` checks in Playwright on every screen, skeleton loaders, toast + inline errors, no layout shift. Remove unused reference pages and assets.

---

## 7. PHASES AND GATES

Work strictly in this order. At the end of each phase: run tests → update traceability → produce walkthrough artifact with evidence → REVIEWER hat checks → continue only if the gate is green.

| Phase | Deliverable | Gate (must pass) |
|---|---|---|
| **P0 Discovery & Plan** | `00_FINDINGS.md`, `PLAN.md`, task list, ADRs for stack, `REQUIREMENTS.md` (20 FR + 10 NFR), threat model v0, repo skeleton, CI, Makefile | All inputs read; every brief line mapped to a requirement; plan approved by me (pause here and show me the plan) |
| **P1 Foundation** | DB schema + migrations, auth/RBAC, audit chain, job queue, model registry skeleton, OpenAPI export, error schema | Auth/RBAC tests, audit-tamper test, OpenAPI validates 3.1 |
| **P2 Ingestion** | Parsers (PDF/DOCX/OCR), provenance, normalisation, flags, PII masking, bulk upload | Golden-set (50) report generated; all 180 seed files ingest without crash; two-column reading-order test; scan CER measured; injection/stuffer flags fire on all 6/8 |
| **P3 Retrieval & Rank** | BM25, dense, RRF, filters, reranker, scoring, calibration, explanation builder | `make eval` runs the 4 variants on dev; explanation-span verifier passes 100 %; blind-perturbation invariance test passes |
| **P4 Agents** | 6 agents + state machine + checkpoints + caps + traces + tool registry, async ranking API | Illegal-transition tests; kill-and-resume test; cap-exceeded test; trace complete; fallback test |
| **P5 Responsible AI** | Approvals workflow, erasure, retention, injection suite, fairness slices, rate limits | Approval-bypass attempt suite passes; erasure test proves absence in every store; injection ASR reported; fairness report written |
| **P6 Frontend** | All 14 screens per §6 matching the reference look | Playwright E2E happy path + empty/error states + axe clean + keyboard-only run |
| **P7 Evaluation** | Full harness, pooling files, labelling sheets, agreement script, CIs, significance, ablations, failure analysis, latency/cost | `make eval` reproduces all tables from a clean clone; results honestly stamped (SYNTHETIC vs human) |
| **P8 Hardening & Docs** | README quick-start, model cards, privacy/retention docs, OpenAPI, demo script, report outline, release | Clean-clone test in a fresh directory/container (`make setup models seed run` works); `v1.0.0` tag; CI green |
| **P9 Final review** | Independent REVIEWER pass vs rubric (§8), gap list, fixes | Every rubric row has an evidence link; no "asserted but unproven" items left |

Use parallel sub-agents/Manager view where tasks are independent (e.g. frontend screens vs eval harness vs docs), but **one owner per module** and merge only after tests pass.

---

## 8. SELF-AUDIT AGAINST THE MARKING RUBRIC (maintain `docs/RUBRIC_EVIDENCE.md`)

| # | Criterion (marks) | Evidence you must be able to point to |
|---|---|---|
| 1 | Definition & requirements (5) | 20 FR + 10 NFR, traceability to tests |
| 2 | Architecture & agents (10) | ≥4 agents, real state machine, tool registry, caps, full traces, resume-after-crash test |
| 3 | Ingestion & data quality (15) | PDF + DOCX + scans, provenance, normalisation, **golden-set 50 metrics** |
| 4 | Retrieval & ranking (20) | Hybrid + rerank, decomposed score & documented weights, ≥10 % nDCG gain (or honest miss), **four ablations** |
| 5 | Models & API (15) | Registry (measured latency), model cards, OpenAPI 3.1, auth, async contract, local fallback demo |
| 6 | Security & responsible AI (10) | Threat model, PII controls, injection suite, audit chain, erasure proof, fairness slices, approvals |
| 7 | Recruiter experience (5) | All screens, explanation drawer, real empty/error states, keyboard access (axe + keyboard E2E) |
| 8 | Evaluation & evidence (10) | Qrels + agreement, nDCG/Recall/MRR, CIs, significance, failure analysis, reproducible run |
| 9 | Deliverables & demo (5) | Clean clone works, tagged release, seeded data, **8-minute narrated demo script** (`docs/DEMO_SCRIPT.md`: timestamped, one scene per rubric row) |
| 10 | Report, viva, contribution (5) | `REPORT_OUTLINE.md` with every claim linked to evidence; a "viva prep" doc: per module, one trade-off explained |

---

## 9. THINGS ONLY THE HUMAN TEAM CAN DO — prepare, don't fake

- Two people independently labelling the pooled results (you supply sheets, rubric, agreement script).
- Recording the eight-minute narrated video (you supply script + a one-command demo setup + seeded accounts).
- Writing the final report and preparing the viva (you supply outline, evidence index, per-module trade-off notes).
- Optional: adding 6–10 real public job postings (check each site's terms) and labelling against them.
- Any instructor-specific requirement not in the brief.

---

## 10. FIRST RESPONSE — what I expect from you right now

1. Confirm you have read all inputs; list anything missing or unreadable.
2. Post `docs/00_FINDINGS.md` summary (≤ 1 page): brief essentials, seed-data traps, reference-app reuse/avoid list, key risks (offline model download, 10 % nDCG headroom, low test-query power, OCR quality, low-resource CPU latency).
3. Post the **P0 plan**: architecture diagram, state-machine diagram, ADR list, draft 20 FR + 10 NFR, task list for P1–P9 with estimates, and the questions (maximum five) you genuinely need answered.
4. **Stop and wait for my approval** before writing implementation code. After approval, execute P1 → P9 autonomously, pausing only at red gates or true blockers, and report at the end of each phase with evidence links.

Begin.
