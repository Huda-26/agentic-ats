# Model Card: deterministic-feature-reranker-v1 (Reranker Fallback)

- **Task:** Offline reranker fallback (top-50)
- **Version:** 1.0
- **Licence:** MIT (in-house)
- **Owner:** ATS Ranking Team
- **Training Data Summary:** No external training data; combines TF-IDF bigram cosine similarity (0.7) with normalized RRF score (0.3).
- **Evaluation Numbers:** Logged automatically in `/api/v1/models` whenever cross-encoder fallback is active.
- **Known Limits:**
  - Lacks deep cross-attention interaction between job requirements and resume evidence.
