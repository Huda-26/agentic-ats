# Agentic ATS — Evidence-Backed Applicant Tracking System

An offline-first, evidence-backed, human-in-the-loop **Agentic Applicant Tracking System** built around a transparent multi-agent RAG + scoring pipeline where human reviewers keep final sign-off over consequential hiring actions.

> **Goal:** *Given a job description, find the right resumes, order them defensibly, show the exact source evidence, and never let the AI make consequential rejection/offer decisions alone.*

## Core Technology Stack
- **Frontend:** **React.js** (`React 18` + `Next.js 15` App Router, TypeScript, Tailwind CSS)
- **Backend:** **Python + FastAPI** (Uvicorn, Pydantic v2, SSE streaming, JWT RBAC)
- **Database:** **PostgreSQL** (`SQLAlchemy 2` + `psycopg` driver + **Alembic** migrations via `DATABASE_URL`; automatically falls back to local **SQLite WAL** only when `DATABASE_URL` is unset)
- **Vector Search:** **FAISS** (`faiss-cpu` `IndexFlatIP` cosine similarity persisted to `dense.faiss`)
- **Agent Framework:** **LangGraph** (`StateGraph` + `MemorySaver` checkpointer orchestrating the cyclic 6-agent pipeline with resume/pause and token/wall-time/iteration caps)
- **AI Models:** **Hugging Face** (`BAAI/bge-small-en-v1.5` embeddings + `cross-encoder/ms-marco-MiniLM-L-6-v2` reranker via `sentence-transformers`/`transformers`, `rapidocr-onnxruntime` OCR, plus deterministic offline fallbacks)

## Key Implemented Features
- **Layout-Aware Ingestion & Provenance:** PyMuPDF (dynamic two-column reading-order detection), `python-docx`, and `rapidocr-onnxruntime` OCR fallback for scanned PDFs; every extracted field and skill span carries `{source_doc_id, page, char_start, char_end, bbox, extractor, confidence}` verified against stored text.
- **Injection & Keyword-Stuffing Quarantine:** Detects tiny/white/off-page hidden text and prompt-injection patterns at parse time, quarantines them from retrieval/scoring, and penalizes unverified skill-list stuffing.
- **Hybrid Retrieval + Cross-Encoder Rerank:** `rank-bm25` + **FAISS** (`IndexFlatIP` over Hugging Face `BAAI/bge-small-en-v1.5` or `tfidf-svd-256-local` fallback) fused via RRF (`k=60`), top-50 reranked via **Hugging Face** `cross-encoder/ms-marco-MiniLM-L-6-v2` (with `deterministic-feature-reranker-v1` fallback).
- **Decomposed Scoring & Evidence-Span Explanations:** Fixed documented weights (`config/scoring.yaml`), must-have coverage gate (capped at `0.59` when missing must-haves), and verified per-criterion evidence spans.
- **LangGraph 6-Agent StateGraph:** `PlannerAgent -> ExtractorAgent -> RetrieverAgent -> RankerAgent -> CriticAgent (-> REVISE loop) -> ComplianceAgent` with LangGraph `MemorySaver` + database checkpoints, iteration/token/wall-time caps, tool whitelist, and persisted step traces.
- **Model Registry & Stack Telemetry (`/api/v1/models`, `/api/v1/health`):** Live measured rolling p95 latencies, active database/vector/agent runtime stack inspection, fallback states, and inspectable model cards (`docs/model_cards/`).
- **Responsible AI & Security:** JWT + RBAC (`admin`, `recruiter`, `approver`, `auditor`), mandatory human approval for rejections/offers, append-only SHA-256 hash-chained audit log (`/api/v1/audit/verify`), and full cross-store candidate erasure (`DELETE /api/v1/resumes/{id}` scrubbing SQL rows + BM25 + `dense.faiss`).
- **Mobile-Responsive Multi-Browser UI:** Workspace console (Overview, Jobs & Criteria, Talent Pool, Shortlist + Explanation Drawer, Pipeline Kanban, Approvals & Outbox, Models & Eval, Audit Chain, Public Candidate Portal) with Light/Dark themes and verified compatibility on Chrome, Edge, and Firefox.

## Quick Start (PostgreSQL or Zero-Config Local SQLite, No Docker)
1. **Install dependencies**:
   - Python: `python -m venv .venv` then `.venv\Scripts\python.exe -m pip install -r backend/requirements.txt`
   - Frontend: `cd frontend && npm.cmd install`
2. **Configure Database (PostgreSQL recommended; SQLite fallback if unset)**:
   - For PostgreSQL: set `$env:DATABASE_URL = "postgresql://postgres:password@localhost:5432/agentic_ats"` and run Alembic migrations:
     `.venv\Scripts\python.exe -m alembic upgrade head`
   - Without `DATABASE_URL`: runs locally on SQLite WAL (`backend/storage/ats.db`). Stamp/upgrade via `.venv\Scripts\python.exe -m alembic upgrade head`.
3. **Cache local Hugging Face models** (optional one-time download into `models_cache/`):
   - `.venv\Scripts\python.exe -m backend.app.scripts.download_models`
4. **Seed database & build BM25 + FAISS indexes** (ingests 180 resumes + 6 JDs from `data/ats_seed_data/`):
   - `.venv\Scripts\python.exe -m backend.app.scripts.seed_db`
5. **Run Backend & Frontend**:
   - Terminal 1: `.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000`
   - Terminal 2: `cd frontend && npm.cmd run dev` (or `npm.cmd run build && npm.cmd run start`)
   - Open `http://127.0.0.1:3000` and sign in with a seeded account (`recruiter` / `Recruiter@123`, `approver` / `Approver@123`, `admin` / `Admin@123`, `auditor` / `Auditor@123`).
6. **Run Tests & Evaluation**:
   - Full backend test suite: `.venv\Scripts\python.exe -m pytest backend/tests -v`
   - Erasure & tamper-detection proof: `.venv\Scripts\python.exe -m pytest backend/tests/security/test_erasure.py -v`
   - 4-ablation synthetic evaluation: `.venv\Scripts\python.exe eval/scripts/run_eval.py`

*(Linux/macOS environments with `make` can run `make setup models seed test eval` using the `Makefile`.)*

## Documentation
- [docs/PLAN.md](docs/PLAN.md) — Scoped build plan & state machine
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 8-minute narrated demo script
- [docs/REPORT_OUTLINE.md](docs/REPORT_OUTLINE.md) — Evidence-linked report outline
- [docs/NOT_DONE.md](docs/NOT_DONE.md) — Honest list of deferred / stubbed items
- [eval/results/summary.md](eval/results/summary.md) — Reproducible evaluation results (SYNTHETIC QRELS)
