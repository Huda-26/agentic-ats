# Model Card: deterministic-rubric-scorer-v1

- **Task:** Decomposed rubric judge & evidence-span aligner
- **Version:** 1.0
- **Licence:** MIT (in-house)
- **Owner:** ATS Scoring Team
- **Training Data Summary:** Deterministic rule-based rubric using `data/taxonomy/skills.yaml` and `config/scoring.yaml` fixed weights.
- **Evaluation Numbers:** 100% span-verification fidelity against stored `clean_text`.
- **Known Limits:**
  - Unrecognized emerging skill synonyms require adding aliases to `skills.yaml`.
  - Intentionally deterministic (no generative LLM hallucination risk; resume text treated purely as data).
