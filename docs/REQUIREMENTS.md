# System Requirements — Agentic ATS (TalentOS)

## Functional Requirements (FR-01 to FR-20)

| ID | Title | Acceptance Criteria |
|---|---|---|
| **FR-01** | Resume Ingestion (PDF/DOCX/Scan) | Single & bulk upload endpoints (`POST /api/v1/resumes/upload`, `POST /api/v1/candidate-portal/apply`) accept `.pdf` and `.docx` up to 10 MB with extension & magic-byte validation. |
| **FR-02** | Layout-Aware Parsing & Provenance | Dynamic two-column reading order reconstruction; every extracted line/skill records `{source_doc_id, page, char_start, char_end, bbox, extractor, confidence}`. |
| **FR-03** | OCR Fallback | Scanned/low-text PDFs fall back automatically to `rapidocr-onnxruntime` and record OCR latency & confidence. |
| **FR-04** | Skill Normalization | Surface terms map to canonical IDs via `data/taxonomy/skills.yaml`, separating `skills_evidenced` (bullet-backed) from `skills_listed` (list-only). |
| **FR-05** | Job Description Management & Extraction | Recruiter/Admin CRUD (`/api/v1/jobs`) + editable criteria groups (`must_have_groups`, `nice_to_have`, `min_years`) with JD provenance & `JDAdvisorAgent` clarity scoring. |
| **FR-06** | Lexical Retrieval (BM25) | Tokenized BM25 index (`rank-bm25`) persisted to `bm25.json` supporting incremental add/delete and top-K lexical matching. |
| **FR-07** | Dense Vector Search (FAISS) | Hugging Face `BAAI/bge-small-en-v1.5` (with offline `tfidf-svd-256-local` fallback) indexed in `faiss.IndexFlatIP` (`dense.faiss`). |
| **FR-08** | Hybrid Fusion & Filters | Reciprocal Rank Fusion (`k=60`) merges BM25 & FAISS hits with min-years/allowed-ID filtering and natural-language query parsing (`TalentSearchAgent`). |
| **FR-09** | Cross-Encoder Top-50 Reranking | Reranks top-50 fused candidates using Hugging Face `cross-encoder/ms-marco-MiniLM-L-6-v2` (with `deterministic-feature-reranker-v1` fallback). |
| **FR-10** | Decomposed Scoring & Must-Have Gate | Explicit weighted subscores from `config/scoring.yaml`, anti-gaming penalties, and tier cap (`<= 0.59`) when missing must-have criteria. |
| **FR-11** | Evidence-Span Explanations & Visual BBox | Every ranked candidate outputs per-criterion evidence spans verified against stored `clean_text` + visual PDF page bounding-box rendering (`/page/{n}`). |
| **FR-12** | LangGraph 6-Agent State Machine | Explicit cyclic `StateGraph` (`Planner -> Extractor -> Retriever -> Ranker -> Critic -> Compliance`) with `MemorySaver` + DB checkpoints, resumability, tool whitelists, and caps. |
| **FR-13** | Run Traces & Live SSE Streaming | Full step trace API (`GET /runs/{id}/trace`) and SSE progress events (`GET /runs/{id}/events`) rendered in the UI. |
| **FR-14** | Model Registry & Model Cards | `GET /models` reports live rolling p95 latency and active/fallback status; `GET /models/{id}/card` serves `docs/model_cards/*.md`. |
| **FR-15** | Mandatory Human Approval Gates | `recommended_reject` / `offer` decisions require an authenticated `approver`/`admin` approval record with reason (`POST /approvals/{id}/decide`). |
| **FR-16** | Hash-Chained Audit Log | Append-only SHA-256 hash-chained `audit_logs` table with tamper detection (`GET /audit/verify`). |
| **FR-17** | Erasure & Retention Governance | `DELETE /resumes/{id}` erases DB rows, uploads, BM25, `dense.faiss`, and trace PII; retention engine (`GET /privacy/retention-report`, `POST /privacy/retention-purge`) purges expired non-hired records. |
| **FR-18** | Prompt-Injection & Stuffing Defense | Hidden (`<=4pt`, white, off-page), unicode-obfuscated, filename, and instruction-like text quarantined from scoring/LLM prompts; unverified skill dumps penalized. |
| **FR-19** | Recruiter Workspace & Candidate Portal | Dashboard, Shortlist + Compare + What-If Simulator, Drag-and-Drop Kanban Pipeline, Approvals + Outbox, Public Portal (Readability + Apply + Status Track). |
| **FR-20** | Evaluation & Fairness Reporting | 4-ablation retrieval harness (`run_eval.py`), Golden-50 parsing (`run_parsing_eval.py`), Fairness slices (`run_fairness_eval.py`), Human QREL Kappa (`agreement.py`), plus live UI QREL grading. |

---

## Non-Functional Requirements (NFR-01 to NFR-10)

| ID | Title | Target / Guarantee |
|---|---|---|
| **NFR-01** | Zero-Docker Clean-Clone Execution | Runs offline/locally via `.venv`, `DATABASE_URL` PostgreSQL or SQLite WAL fallback, and cached Hugging Face/fallback models. |
| **NFR-02** | Ranking Latency Budget | Warm ranking completes cleanly via async SSE streaming without blocking API workers (fallback mode <1s; local CPU Cross-Encoder ~8–13s p95). |
| **NFR-03** | Zero Variable API Cost Baseline | `$0.00` per 1,000 rankings using local Hugging Face / deterministic models (`ATS_OFFLINE_ONLY=true`). |
| **NFR-04** | Reproducible Evaluation | Fixed random seeds (`seed=2026`), versioned configs (`scoring-v1.0.0`), and explicit SYNTHETIC vs. human QREL stamping. |
| **NFR-05** | OpenAPI 3.1 Conformance | FastAPI auto-generates OpenAPI schema exported at `docs/openapi.json`; RFC 7807 `application/problem+json` errors. |
| **NFR-06** | Security Baselines | Password hashing (PBKDF2/bcrypt), JWT RBAC, upload size/MIME validation, configurable CORS (`ATS_CORS_ORIGINS`), and route rate limiting. |
| **NFR-07** | Privacy by Default | Masked resume text (`masked_text`) served by default; raw PII views restricted by role and audit-logged. |
| **NFR-08** | Accessibility & Multi-Browser Support | Keyboard navigation (`⌘K`, `Esc` drawer close, focus rings), ARIA labels, mobile responsive (`390×844`), verified on Chrome, Edge, and Firefox. |
| **NFR-09** | Request Observability | Every API response includes `X-Request-ID` and `X-Response-Time-Ms` headers alongside structured `ModelInvocation` telemetry. |
| **NFR-10** | Maintainability & CI Verification | Automated unit, integration, and security tests (`pytest backend/tests`) plus Next.js production build checks in `.github/workflows/ci.yml`. |
