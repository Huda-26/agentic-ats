# Not Done / Deferred Scope

Per the 48-hour priority override, only the **KEEP** list was implemented and verified. The following items from the full Master Prompt / brief are intentionally deferred or stubbed:

1. **Human Relevance Labelling & Inter-Annotator Agreement (`agreement.py`)**
   - `eval/scripts/run_eval.py` evaluates against `data/ats_seed_data/qrels/qrels_synthetic.tsv` and labels every output **SYNTHETIC QRELS**.
   - Dual-human pooled labelling (`pool_J0X.csv`) and Cohen's/weighted kappa agreement remain for the human team.
2. **Score Calibration Plot & Fitted Isotonic/Logistic Calibrator**
   - Uses fixed documented weights in `config/scoring.yaml` (`scoring-v1.0.0`) rather than a fitted calibrator trained on dev queries.
3. **LLM-based Rubric Judge (External Vendor API)**
   - Uses the local deterministic rubric scorer (`deterministic-rubric-scorer-v1`) so the system runs 100% offline with zero paid API keys.
4. **Golden-Set 50-Resume Parsing Breakdown (`parsing_eval.{json,md}`)**
   - Unit tests verify 2-column reading order, DOCX provenance, scanned OCR, all 6 injections, and all 8 stuffers; `eval/scripts/run_eval.py` reports OCR CER on the 9 scans. Full field-level F1 across a 50-resume stratified slice is deferred.
5. **Expanded Injection Red-Team Variants & Fairness Narrative (`injection.md`, `fairness.md`)**
   - All 6 seed injection resumes are quarantined and tested, and blind-mode counterfactual invariance is unit-tested; 20+ additional synthetic unicode/filename variants and demographic slice markdown are deferred.
6. **Scheduled Retention Purge Job**
   - Candidate erasure (`DELETE /api/v1/resumes/{id}`) is fully implemented and proven across every store; automated time-based retention sweeping is deferred.
7. **Playwright E2E + Axe Accessibility Automation & Load Testing**
   - Accessibility basics (skip link, focus-visible rings, Esc drawer close, ARIA roles/labels) are built into the UI, and the full end-to-end flow is verified in the live browser; automated Playwright + axe-core + Locust scripts are deferred.
8. **PostgreSQL & Docker Compose**
   - Uses local SQLite (WAL) with portable SQLAlchemy 2 models per the no-Docker override.
9. **Requirements / Traceability / Threat Model / ADRs**
   - Condensed plan and build state are tracked in `docs/PLAN.md`; formal 20 FR + 10 NFR matrix, STRIDE `THREAT_MODEL.md`, and `docs/adr/` are deferred.
