# Remaining Human / Production Scope

Most technical deliverables from [MASTER_PROMPT.md](MASTER_PROMPT.md) are implemented and tested (ingestion, hybrid BM25 + FAISS retrieval, Hugging Face cross-encoder reranking, LangGraph 6-agent pipeline, PostgreSQL/Alembic migrations, GDPR erasure & retention, 26-variant injection suite, golden-50 parsing eval, demographic fairness eval, pooling/kappa script, STRIDE threat model, FR/NFR traceability, ADRs, and CI workflow).

The remaining items strictly belong to **human team execution** or **external cloud infrastructure**:

1. **Double-Blind Human QREL Labelling:**
   - Blank pooling sheets (`eval/labeling/pool_J01.csv`–`J06.csv`), [RUBRIC.md](../eval/labeling/RUBRIC.md), and [agreement.py](../eval/scripts/agreement.py) (Cohen's & quadratic weighted kappa) are ready for two independent human labelers. Until human labels are collected, `eval/results/summary.md` remains honestly stamped **SYNTHETIC QRELS**.
2. **8-Minute Narrated Demo Video:**
   - Timestamped walkthrough script is ready in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for recording by the presenter.
3. **Production SaaS Cloud Ops (When Deploying to Public Market Customers):**
   - Managed PostgreSQL server (`DATABASE_URL=postgresql://...`) + Redis-backed distributed rate limiting/background workers + S3/R2 object storage + `HttpOnly` cookie session hardening + GPU/ONNX cross-encoder serving for `<1s` p95 latency at 10k+ resume scale.
