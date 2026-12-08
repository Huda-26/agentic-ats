# ADR-002: Explicit 6-Agent Pipeline Orchestrated via LangGraph StateGraph

- **Status:** Accepted
- **Context:** Free-running autonomous agent loops risk infinite token consumption, opaque state transitions, and accidental bypassing of compliance gates.
- **Decision:** Implement an explicit cyclic **LangGraph `StateGraph`** (`PipelineGraphState`) backed by `MemorySaver` and database `RankingRun` checkpoints (`PLANNED -> JD_EXTRACTED -> RETRIEVED -> RANKED -> CRITIQUED -> [REVISE <= N] -> COMPLIANCE_CHECKED -> AWAITING_HUMAN -> COMPLETED`). Enforce hard caps (`max_iterations`, `max_wall_time_s`, `max_tokens`) and per-agent tool whitelists (`TOOL_REGISTRY`).
- **Consequences:** Preserves LangGraph ecosystem compatibility and visual trace introspection while making every transition testable (`IllegalStateTransitionError`) and crash-resumable (`pause_after_state`).
