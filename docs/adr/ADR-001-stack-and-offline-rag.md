# ADR-001: Offline-First Dual-Path RAG & Model Stack

- **Status:** Accepted
- **Context:** The system must run deterministically without paid vendor API keys or internet connectivity while still supporting full neural embedding and cross-encoder reranking.
- **Decision:** Use **FAISS (`IndexFlatIP`)** over **Hugging Face `BAAI/bge-small-en-v1.5`** combined with **BM25 (`rank-bm25`)** via Reciprocal Rank Fusion (`k=60`), followed by **Hugging Face `cross-encoder/ms-marco-MiniLM-L-6-v2`** reranking on top-50 candidates. Provide honest deterministic local fallbacks (`tfidf-svd-256-local`, `deterministic-feature-reranker-v1`, `deterministic-template-llm-v1`) tracked explicitly in `/api/v1/models`.
- **Consequences:** Enables `$0.00` local cost baseline and graceful degradation in constrained environments, while preserving clear latency telemetry (`p95_latency_ms`) for both neural and fallback models.
