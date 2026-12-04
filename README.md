# Agentic ATS — Evidence-Backed Applicant Tracking System

An offline-first, evidence-backed, human-in-the-loop **Agentic Applicant Tracking System** built with FastAPI, SQLite (WAL), hybrid BM25 + dense + RRF retrieval, cross-encoder top-50 reranking, an explicit 6-agent state machine, and a Next.js 15 recruiter console.

> **Goal:** *Given a job description, find the right resumes, order them defensibly, show the evidence, and never let the machine make the final consequential call alone.*

## Key Implemented Features
- **Layout-aware Ingestion & Provenance:** PyMuPDF (dynamic two-column reading-order detection), `python-docx`, and `rapidocr-onnxruntime` OCR fallback for scanned PDFs; every extracted field and skill span carries `{source_doc_id, page, char_start, char_end, bbox, extractor, confidence}` verified against stored text.
- **Injection & Keyword-Stuffing Quarantine:** Detects tiny/white/off-page hidden text and prompt-injection patterns at parse time, quarantines them from retrieval/scoring, and penalizes unverified skill-list stuffing.
- **Hybrid Retrieval + Cross-Encoder Rerank:** `rank-bm25` + `BAAI/bge-small-en-v1.5` (with offline `tfidf-svd-256-local` fallback) fused via RRF (`k=60`), top-50 reranked via `cross-encoder/ms-marco-MiniLM-L-6-v2` (with `deterministic-feature-reranker-v1` fallback).
- **Decomposed Scoring & Evidence-Span Explanations:** Fixed documented weights (`config/scoring.yaml`), must-have coverage gate (capped at 0.59 when missing must-haves), and verified per-criterion evidence spans.
- **6-Agent State Machine:** `PlannerAgent -> ExtractorAgent -> RetrieverAgent -> RankerAgent -> CriticAgent -> ComplianceAgent` with explicit transition table, SQLite checkpoints (resumable), iteration/token/wall-time caps, tool whitelist, and persisted step traces.
- **Model Registry (`/api/v1/models`):** Live measured rolling p95 latencies, fallback states, and model cards (`docs/model_cards/`).
- **Responsible AI & Security:** JWT + RBAC (`admin`, `recruiter`, `approver`, `auditor`), mandatory human approval for rejections/offers, append-only SHA-256 hash-chained audit log (`/api/v1/audit/verify`), and full cross-store candidate erasure (`DELETE /api/v1/resumes/{id}`).
- **7 UI Screens:** Dashboard (matching `reference/ui/dashboard_reference.png`), Jobs, Talent Pool & Upload, Shortlist, Explanation Drawer, Approvals Queue, Models & Eval, plus Audit Log & Login.

## Quick Start (Windows / Local SQLite, No Docker)
1. **Install dependencies** (creates `.venv` + installs `frontend/node_modules`):
   - Python: `python -m venv .venv` then `.venv\Scripts\python.exe -m pip install -r backend/requirements.txt`
   - Frontend: `cd frontend && npm.cmd install`
2. **Cache local models** (one-time download into `models_cache/`):
   - `.venv\Scripts\python.exe -m backend.app.scripts.download_models`
3. **Seed database & build indexes** (ingests 180 resumes + 6 JDs from `data/ats_seed_data/`):
   - `.venv\Scripts\python.exe -m backend.app.scripts.seed_db`
4. **Run Backend & Frontend**:
   - Terminal 1: `.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000`
   - Terminal 2: `cd frontend && npm.cmd run dev` (or `npm.cmd run build && npm.cmd run start`)
   - Open `http://127.0.0.1:3000` and sign in with a seeded account (`recruiter` / `Recruiter@123`, `approver` / `Approver@123`, `admin` / `Admin@123`, `auditor` / `Auditor@123`).
5. **Run Tests & Evaluation**:
   - Full backend test suite (11 tests): `.venv\Scripts\python.exe -m pytest backend/tests -v`
   - Erasure & tamper-detection proof: `.venv\Scripts\python.exe -m pytest backend/tests/security/test_erasure.py -v`
   - 4-ablation synthetic evaluation: `.venv\Scripts\python.exe eval/scripts/run_eval.py`

*(Linux/macOS environments with `make` can run `make setup models seed test eval` using the `Makefile`.)*

## Documentation
- [docs/PLAN.md](docs/PLAN.md) — Scoped build plan & state machine
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 8-minute narrated demo script
- [docs/REPORT_OUTLINE.md](docs/REPORT_OUTLINE.md) — Evidence-linked report outline
- [docs/NOT_DONE.md](docs/NOT_DONE.md) — Honest list of deferred / stubbed items
- [eval/results/summary.md](eval/results/summary.md) — Reproducible evaluation results (SYNTHETIC QRELS)
