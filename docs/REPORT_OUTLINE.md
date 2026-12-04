# Final Report Outline — Agentic ATS

> Every quantitative claim below cites verified outputs from `eval/results/summary.json`, `backend/tests/`, or `evidence/screenshots/`.

## 1. Problem & Requirements Scope
- Goal: bridge brittle keyword filters and unconstrained LLM prompts with a layered IR + rerank + explicit agentic state machine.
- Scoped deliverables and deferred items documented honestly in [docs/NOT_DONE.md](NOT_DONE.md).

## 2. System Architecture & 6-Agent State Machine
- **Stack:** FastAPI + OpenAPI 3.1 ([docs/openapi.json](openapi.json)), SQLite WAL (`backend/app/db/models.py`), Next.js 15 + Tailwind + Recharts (`frontend/`).
- **State Machine (`backend/app/agents/state_machine.py`):**
  - Explicit `ALLOWED_TRANSITIONS` table: `PLANNED -> JD_EXTRACTED -> RETRIEVED -> RANKED -> CRITIQUED -> (REVISE <= 2 -> RETRIEVED) -> COMPLIANCE_CHECKED -> AWAITING_HUMAN -> COMPLETED | FAILED | FAILED_CAP_EXCEEDED | CANCELLED`.
  - Verified by `test_illegal_state_transition_and_tool_whitelist`, `test_checkpoint_pause_and_resume_and_cap_exceeded` in [backend/tests/integration/test_agents_and_api.py](../backend/tests/integration/test_agents_and_api.py).

## 3. Ingestion, Provenance, OCR & Quarantine
- Dynamic two-column reading-order detector (`_order_pdf_blocks_for_page` in `backend/app/ingest/parser.py`), DOCX parser, and `rapidocr-onnxruntime` OCR fallback.
- **Observed trap coverage:** 6/6 seed prompt-injection resumes quarantined (`clean_text` excludes instruction text); 8/8 keyword stuffers flagged (`stuffing_score > 0.3`).
- **Observed OCR CER on 9 scans** (`eval/results/summary.json`): ranges from `0.1269` (`R013`) to `0.3154` (`R111`).
- **Verified by:** [backend/tests/unit/test_ingest.py](../backend/tests/unit/test_ingest.py) (5 tests passing).

## 4. Hybrid Retrieval, Reranking & Decomposed Scoring
- **Pipeline:** `BM25Okapi` + `BAAI/bge-small-en-v1.5` (384-d) fused with RRF (`k=60`), top-50 reranked with `cross-encoder/ms-marco-MiniLM-L-6-v2`, scored via fixed weights (`config/scoring.yaml`) with 0.59 must-have gap cap.
- **Span & fairness verification:** `verify_explanation_spans` asserts 100% verbatim match against `clean_text[char_start:char_end]`; `test_blind_perturbation_invariance` verifies zero score change when masking PII.

## 5. Evaluation Results (SYNTHETIC QRELS)
> **Disclosure:** All metrics below were computed on `data/ats_seed_data/qrels/qrels_synthetic.tsv` (**SYNTHETIC QRELS — development result, not human-judged**). Split committed prior to evaluation in `eval/split.json`: dev = `J01–J03`, test = `J04–J06`.

| Split | Variant | nDCG@10 (95% CI) | Recall@50 (95% CI) | MRR (95% CI) |
|---|---|---|---|---|
| Test (`J04–J06`) | `bm25` | 0.7273 [0.5236, 0.8588] | 0.9158 [0.8000, 1.0000] | 0.8333 [0.5000, 1.0000] |
| Test (`J04–J06`) | `dense` | 0.6510 [0.3116, 0.8403] | 0.9481 [0.9000, 1.0000] | 0.8333 [0.5000, 1.0000] |
| Test (`J04–J06`) | `hybrid` | 0.7201 [0.4393, 0.9008] | 0.9306 [0.9000, 0.9474] | 0.8333 [0.5000, 1.0000] |
| Test (`J04–J06`) | `hybrid_rerank` | 0.9877 [0.9631, 1.0000] | 0.9306 [0.9000, 0.9474] | 1.0000 [1.0000, 1.0000] |
| All (`J01–J06`) | `bm25` | 0.7538 [0.6519, 0.8383] | 0.9110 [0.8506, 0.9690] | 0.9167 [0.7500, 1.0000] |
| All (`J01–J06`) | `dense` | 0.7310 [0.5570, 0.8420] | 0.9562 [0.9259, 0.9852] | 0.9167 [0.7500, 1.0000] |
| All (`J01–J06`) | `hybrid` | 0.7781 [0.6378, 0.8698] | 0.9363 [0.9117, 0.9648] | 0.9167 [0.7500, 1.0000] |
| All (`J01–J06`) | `hybrid_rerank` | 0.9531 [0.9169, 0.9874] | 0.9363 [0.9117, 0.9648] | 1.0000 [1.0000, 1.0000] |

- **Honest negatives & failure analysis:**
  - `dense` alone underperformed `bm25` on `J06` (`0.3116` vs `0.5236`), showing dense embeddings struggle when queries require exact multi-stack intersections (`React + Node.js/Python + SQL + REST APIs`).
  - On `J03`, `hybrid_rerank` (`0.8783`) slightly trailed `hybrid` (`0.8892`), illustrating cross-encoder variance on frontend acronym queries; with `n=3` test queries, statistical power is inherently low.
- **Latency & Cost:** Measured per-query p95 latency = `7949.14 ms` across 180 resumes on local CPU; API inference cost = `$0.00` per 1,000 rankings.

## 6. Governance: Model Registry, Human Approvals, Hash-Chained Audit & Erasure
- `/api/v1/models` exposes rolling p95 latency and model cards ([docs/model_cards/](model_cards/)).
- Structural approval gate (`backend/app/compliance/approvals.py`) blocks `recruiter` from approving rejections (HTTP 403) and blocks direct adverse status updates without an `Approval` row.
- Hash-chained audit log (`backend/app/audit/service.py`) detects single-row tampering; `erase_candidate` removes all candidate state across DB, uploaded files, BM25/dense indexes, and trace PII (`backend/tests/security/test_erasure.py`).
