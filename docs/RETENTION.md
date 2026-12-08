# Data Retention Policy & Purge Procedure

1. **Configurable SLA:** Governed by `ATS_RETENTION_DAYS` (default: `365` days in `backend/app/core/config.py`).
2. **Hired Candidate Protection:** Any candidate in `CandidatePipeline` with `stage == "hired"` is exempted from automated candidate pool purge (`protected_hired_count`).
3. **Dry-Run Auditing:** `GET /api/v1/privacy/retention-report` and `POST /api/v1/privacy/retention-purge?dry_run=true` inspect expired non-hired resumes without mutating any store.
4. **Destructive Purge Execution:** `POST /api/v1/privacy/retention-purge?dry_run=false` (restricted to `admin` / `approver` roles) executes full cross-store deletion via `erase_candidate()` and logs `retention_purge_executed` to the hash-chained audit log.
5. **UI Controls:** View retention counts and execute safe dry-run checks directly in the Audit Chain workspace (`/audit`).
