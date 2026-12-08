# Self-Audit Rubric Evidence (`MASTER_PROMPT.md §8`)

| # | Criterion | Primary Evidence in Repository |
|---|---|---|
| 1 | Definition & requirements | [REQUIREMENTS.md](REQUIREMENTS.md) (20 FR + 10 NFR), [TRACEABILITY.md](TRACEABILITY.md), [PLAN.md](PLAN.md) |
| 2 | Architecture & agents | [state_machine.py](../backend/app/agents/state_machine.py) (`LangGraph StateGraph`, 6 core agents + 6 advisory/workflow/public agents), [test_agents_and_api.py](../backend/tests/integration/test_agents_and_api.py) |
| 3 | Ingestion & data quality | [parser.py](../backend/app/ingest/parser.py), [normalizer.py](../backend/app/ingest/normalizer.py), [parsing_eval.md](../eval/results/parsing_eval.md), [test_ingest.py](../backend/tests/unit/test_ingest.py) |
| 4 | Retrieval & ranking | [bm25_index.py](../backend/app/retrieval/bm25_index.py), [dense_index.py](../backend/app/retrieval/dense_index.py) (`FAISS`), [reranker.py](../backend/app/rerank/reranker.py), [scorer.py](../backend/app/scoring/scorer.py), [summary.md](../eval/results/summary.md) (`+35.80%` test nDCG@10 gain) |
| 5 | Models & API | [service.py](../backend/app/registry/service.py), [model_cards/](model_cards/), [openapi.json](openapi.json), [routes.py](../backend/app/api/routes.py) |
| 6 | Security & responsible AI | [THREAT_MODEL.md](THREAT_MODEL.md), [test_injection.py](../backend/tests/security/test_injection.py), [test_erasure.py](../backend/tests/security/test_erasure.py), [test_retention.py](../backend/tests/security/test_retention.py), [injection.md](../eval/results/injection.md), [fairness.md](../eval/results/fairness.md) |
| 7 | Recruiter experience | [frontend/](../frontend/), [UI_UX_DESIGN_SYSTEM.md](UI_UX_DESIGN_SYSTEM.md), `/pipeline` DnD, `/candidate-portal` Apply & Status, `/audit` Retention panel |
| 8 | Evaluation & evidence | [run_eval.py](../eval/scripts/run_eval.py), [run_parsing_eval.py](../eval/scripts/run_parsing_eval.py), [run_fairness_eval.py](../eval/scripts/run_fairness_eval.py), [agreement.py](../eval/scripts/agreement.py), [RUBRIC.md](../eval/labeling/RUBRIC.md) |
| 9 | Deliverables & demo | [README.md](../README.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [.github/workflows/ci.yml](../.github/workflows/ci.yml) |
| 10 | Report, viva & honesty | [REPORT_OUTLINE.md](REPORT_OUTLINE.md), [NOT_DONE.md](NOT_DONE.md), [adr/](adr/) |
