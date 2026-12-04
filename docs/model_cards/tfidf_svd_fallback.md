# Model Card: tfidf-svd-256-local (Embedding Fallback)

- **Task:** Offline dense embedding fallback
- **Version:** 1.0 (256 dimensions)
- **Licence:** BSD-3-Clause (scikit-learn)
- **Owner:** ATS Retrieval Team
- **Training Data Summary:** Unsupervised TF-IDF (unigrams+bigrams) + TruncatedSVD fit deterministically on the active local resume corpus (`random_state=2026`).
- **Evaluation Numbers:** Measured when `ATS_USE_FALLBACK_MODELS=true` or when `bge-small-en-v1.5` is not cached locally.
- **Known Limits:**
  - Captures co-occurrence / LSA semantics rather than deep neural paraphrases.
  - Must be refit when the corpus changes significantly.
