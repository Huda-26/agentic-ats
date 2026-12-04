# 8-Minute Narrated Demo Script — Agentic ATS

1. **[0:00–1:00] Problem & Architecture Overview**
   - Introduce the one-sentence goal: *"Given a job description, find the right resumes, order them defensibly, show the evidence, and never let the machine make the final consequential call alone."*
   - Show `docs/PLAN.md` and `config/scoring.yaml` (SQLite WAL, offline local models, explicit 6-agent state machine).
2. **[1:00–2:15] Login & Enterprise Dashboard (`/login` -> `/dashboard`)**
   - Sign in as `recruiter` (`Recruiter@123`).
   - Walk through the Work Platform ATS shell: dark-navy icon rail, pastel status tiles computed live from SQLite, pipeline security counters (quarantined injections, keyword stuffers), Jobs Overview table, and Registered Models health panel.
3. **[2:15–3:30] Ingestion, OCR & Injection/Stuffing Quarantine (`/upload`)**
   - Upload a test resume PDF/DOCX via the Upload dropzone.
   - Filter by `Injection` (show all 6 seed injection resumes quarantined with hidden white/3pt text warning) and `Stuffed` (8 keyword stuffers flagged) and `Scanned` (RapidOCR extraction).
   - Toggle `Show Raw PII` vs `Mask PII` to demonstrate privacy controls.
4. **[3:30–4:45] Job Criteria & 6-Agent State Machine Ranking (`/jobs` -> `/shortlist`)**
   - Open `J01 — Backend Python Engineer` in `/jobs`, show extracted must-have groups and min-years, toggle Blind Mode if desired, and click **Run Ranking Pipeline**.
   - On `/shortlist`, click **Agent Trace** to inspect the 6-agent execution trace (`PlannerAgent -> ExtractorAgent -> RetrieverAgent -> RankerAgent -> CriticAgent -> ComplianceAgent`) with input hashes, tool call latencies, and token counts.
5. **[4:45–6:00] Evidence-Span Explanation Drawer & Must-Have Gate**
   - Click **Explain** on Rank #1 candidate. Show decomposed subscores (`must_have_coverage`, `experience_fit`, `semantic_relevance`, `evidence_strength`, `nice_to_have_coverage`), weights, and "why #1 beats #2".
   - Click a per-criterion evidence span (`p.1 [start:end]`) and show the exact highlighted text in the Resume Evidence Viewer.
   - Open a lower-ranked candidate with missing must-haves to show the 59% cap and explicit gap chips.
6. **[6:00–7:00] Human Approval Gate & Hash-Chained Audit (`/approvals` -> `/audit`)**
   - Click **Propose Reject** on a candidate with missing must-haves; show it moves to `pending_approval`.
   - Sign in as `approver` (`Approver@123`), open `/approvals`, enter a mandatory reason, and click **Approve**.
   - Open `/audit` and click **Verify Hash Chain** to prove SHA-256 chain integrity across every action.
7. **[7:00–8:00] Model Registry, Eval Ablations & Erasure (`/models` + CLI)**
   - Open `/models` to inspect `/api/v1/models` (measured rolling p95 latency + Model Cards) and the 4-ablation evaluation results (labelled **SYNTHETIC QRELS**).
   - Mention `make erasure-demo` (`pytest backend/tests/security/test_erasure.py`) proving full candidate removal across DB, files, BM25/dense indexes, and traces with a non-PII audit tombstone.
