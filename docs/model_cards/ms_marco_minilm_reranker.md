# Model Card: cross-encoder/ms-marco-MiniLM-L-6-v2

- **Task:** Cross-encoder reranker (top-50)
- **Version:** 2.0
- **Licence:** Apache-2.0
- **Owner:** ATS Ranking Team
- **Training Data Summary:** MiniLM-L6 cross-encoder fine-tuned on MS MARCO passage ranking (500k+ query-passage pairs).
- **Evaluation Numbers:** See `eval/results/summary.md` (`hybrid_rerank` ablation).
- **Known Limits:**
  - Trained on web search passages rather than structured CVs.
  - Restricted to top-50 candidates from RRF fusion due to quadratic attention latency.
  - Input truncated to first 2,000 characters on CPU for latency budget compliance.
