# Model Card: BAAI/bge-small-en-v1.5

- **Task:** Dense passage/resume embedding
- **Version:** 1.5 (384 dimensions)
- **Licence:** MIT
- **Owner:** ATS Retrieval Team
- **Training Data Summary:** Pre-trained with RetroMAE and contrastively fine-tuned on ~200M English text pairs (MS MARCO, NQ, NLI, synthetic retrieval pairs).
- **Evaluation Numbers:** See `eval/results/summary.md` (measured on `ats_seed_data` synthetic qrels).
- **Known Limits:**
  - 512-token context limit; long resumes are truncated unless chunked.
  - Exact rare acronyms (`k8s`, `dbt`) benefit from BM25 hybrid fusion via RRF.
  - Does not read protected attributes when `blind_mode=true` (masked text).
