# Model Card: deterministic-template-llm-v1 / Pluggable LLM Router

- **Task:** Advisory generative agent router (`interview_kit`, `recruiter_brief`, `jd_advisor`)
- **Version:** 1.0
- **Licence:** MIT (in-house router) / Provider-dependent when Ollama, Gemini, or OpenAI-compatible endpoints are configured
- **Owner:** ATS Agents Team
- **Training Data Summary:** Fallback (`deterministic-template-llm-v1`) uses zero external training data and generates grounded questions, executive summaries, and outreach drafts from verified `ProvenanceSpan` IDs and `scoring.yaml` criteria. External providers (`ollama`, `openai`, `gemini`) are configured purely via `ATS_LLM_*` environment variables.
- **Known Limits:**
  - Never receives `quarantined_spans` or raw unsanitized text; all candidate data is enclosed in `<verified_evidence_data>` delimiters.
  - Draft outreach emails require explicit human review and never send automatically.
