# Requirements Traceability Matrix

| Req ID | Implementing Module(s) | API / CLI Surface | Verification Test / Artifact |
|---|---|---|---|
| **FR-01** | `backend/app/ingest/service.py`, `backend/app/api/routes.py` | `POST /resumes/upload`, `POST /candidate-portal/apply` | `test_public_portal_apply_status_and_retention_endpoints` |
| **FR-02** | `backend/app/ingest/parser.py` | `GET /resumes/{id}` | `test_parse_two_column_pdf_reading_order`, `test_parse_docx_with_provenance` |
| **FR-03** | `backend/app/ingest/parser.py` (`RapidOCR`) | `GET /resumes/{id}`, `POST /candidate-portal/readability` | `test_parse_scanned_pdf_via_ocr`, `eval/results/parsing_eval.md` |
| **FR-04** | `backend/app/ingest/normalizer.py`, `data/taxonomy/skills.yaml` | `GET /resumes/{id}` | `test_parse_docx_with_provenance` |
| **FR-05** | `backend/app/api/routes.py`, `backend/app/agents/advisory_agents.py` | `GET/POST/PATCH /jobs`, `POST /jobs/{id}/advise` | `test_e1_advisory_agents_and_model_registry` |
| **FR-06** | `backend/app/retrieval/bm25_index.py` | `POST /rankings`, `POST /resumes/search` | `test_hybrid_rerank_score_and_span_verification` |
| **FR-07** | `backend/app/retrieval/dense_index.py` (`faiss.IndexFlatIP`) | `POST /rankings`, `POST /resumes/search` | `test_faiss_index_flat_ip_persist_reload_and_search` |
| **FR-08** | `backend/app/retrieval/hybrid.py`, `backend/app/agents/workflow_agents.py` | `POST /rankings`, `POST /resumes/search` | `test_fairness_audit_nl_search_and_whatif_simulator` |
| **FR-09** | `backend/app/rerank/reranker.py` | `POST /rankings` | `test_hybrid_rerank_score_and_span_verification` |
| **FR-10** | `backend/app/scoring/scorer.py`, `config/scoring.yaml` | `GET /rankings/{id}`, `POST /rankings/{id}/simulate` | `test_hybrid_rerank_score_and_span_verification`, `test_blind_perturbation_invariance` |
| **FR-11** | `backend/app/scoring/explainer.py`, `backend/app/api/routes.py` | `GET /rankings/{id}`, `GET /resumes/{id}/page/{n}` | `test_e3_pdf_page_render_and_ingestion_intelligence` |
| **FR-12** | `backend/app/agents/state_machine.py` (`LangGraph StateGraph`) | `POST /rankings` | `test_checkpoint_pause_and_resume_and_cap_exceeded`, `test_langgraph_state_graph_structure` |
| **FR-13** | `backend/app/api/routes.py` | `GET /runs/{id}/trace`, `GET /runs/{id}/events` | `test_full_api_ranking_trace_models_and_approvals`, `test_e2_sse_events_and_candidate_compare` |
| **FR-14** | `backend/app/registry/service.py`, `docs/model_cards/*.md` | `GET /models`, `GET /models/{id}/card` | `test_full_api_ranking_trace_models_and_approvals` |
| **FR-15** | `backend/app/compliance/approvals.py` | `POST /approvals`, `POST /approvals/{id}/decide` | `test_full_api_ranking_trace_models_and_approvals`, `test_pipeline_scorecard_outbox_and_human_qrels` |
| **FR-16** | `backend/app/audit/service.py` | `GET /audit`, `GET /audit/verify` | `test_erasure_removes_from_all_stores_and_audit_tamper_detection` |
| **FR-17** | `backend/app/compliance/erasure.py`, `backend/app/compliance/retention.py` | `DELETE /resumes/{id}`, `GET/POST /privacy/retention-*` | `test_erasure_removes_from_all_stores_and_audit_tamper_detection`, `test_retention_dry_run_hired_protection_and_live_purge` |
| **FR-18** | `backend/app/ingest/parser.py`, `backend/app/llm/router.py` | `POST /resumes/upload`, `GET /resumes/{id}` | `test_all_seed_injections_and_stuffers_detected`, `test_seed_injections_and_20_adversarial_variants_blocked` |
| **FR-19** | `frontend/app/*`, `frontend/components/*` | Next.js Routes (`/dashboard`, `/shortlist`, `/pipeline`, `/candidate-portal`, `/audit`) | Playwright cross-browser & mobile E2E passes |
| **FR-20** | `eval/scripts/*.py`, `backend/app/agents/workflow_agents.py` | `GET/POST /eval/qrels`, `GET /eval/results` | `eval/results/summary.md`, `parsing_eval.md`, `fairness.md`, `injection.md` |
| **NFR-01..NFR-10** | `backend/app/core/config.py`, `backend/app/db/database.py`, `backend/app/main.py` | `GET /health`, `alembic upgrade head`, `.github/workflows/ci.yml` | `test_postgresql_url_normalization_and_sqlite_fallback`, `test_alembic_upgrade_head_creates_schema` |
