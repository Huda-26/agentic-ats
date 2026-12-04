# Project Plan — Agentic ATS (48-Hour Scoped Build)

## Scope (KEEP List)
1. PDF/DOCX parse with provenance (`{value, source_doc_id, page, char_start, char_end, bbox, extractor, confidence}`) + OCR fallback for scanned PDFs.
2. Injection & keyword-stuffing detection & quarantine (hidden/white/tiny text + instruction patterns).
3. Hybrid retrieval: BM25 + dense embeddings + Reciprocal Rank Fusion (RRF, k=60).
4. Cross-encoder rerank of top-50 (with deterministic local fallback).
5. Decomposed fixed-weight score (`must_have_coverage`, `experience_fit`, `semantic_relevance`, `evidence_strength`, `nice_to_have_coverage`, minus `stuffing_penalty` and `injection_flag_penalty`, plus must-have gap cap).
6. Per-criterion evidence-span explanations verified against stored resume text.
7. 6 agents (`Planner`, `Extractor`, `Retriever`, `Ranker`, `Critic`, `Compliance`) on an explicit serializable state machine with checkpoints, caps, tool whitelist, and persisted step traces.
8. `/api/v1/models` + `/api/v1/models/{id}/card` with measured rolling p95 latency and `docs/model_cards/*.md`.
9. Human approval workflow for rejection/offer (`recommended_reject -> pending_approval -> approved|overridden`) + append-only hash-chained audit log + `/api/v1/audit/verify`.
10. Candidate erasure across all stores (DB, files, indexes, traces PII) with automated proof test.
11. One evaluation script (`eval/scripts/run_eval.py`) running 4 ablations (`bm25`, `dense`, `hybrid`, `hybrid_rerank`) with nDCG@10, Recall@50, MRR, and bootstrap 95% CIs on `qrels_synthetic.tsv` (explicitly labelled SYNTHETIC).
12. 7 UI screens matching `reference/ui/dashboard_reference.png`: Dashboard, Jobs, Upload/Pool, Shortlist, Explanation Drawer, Approvals, Models+Eval (plus Login & Audit viewer integrated cleanly).
13. SQLite (WAL) storage, zero Docker required.

## Build Order & Progress
- [x] Step 1: `.gitignore`, project skeleton, `Makefile`, shared types, `README.md` stub
- [x] Step 2: Backend: ingest -> index -> rank -> explanations, tested on `data/ats_seed_data`
- [x] Step 3: Backend: state machine & 6 agents, traces, model registry, approvals, audit, erasure, auth
- [x] Step 4: Frontend: app shell & dashboard from reference screenshot + 6 other screens connected to real API (**GATE PASSED**: `upload -> rank -> open explanation -> approve a reject -> view audit` in live Chrome)
- [x] Step 5: Eval script & results in `eval/results/`
- [x] Step 6: Docs: `README.md` quick start, `docs/DEMO_SCRIPT.md`, `docs/REPORT_OUTLINE.md`, `docs/NOT_DONE.md`
