// Shared TypeScript contracts aligned with backend Pydantic schemas

export type UserRole = 'admin' | 'recruiter' | 'approver' | 'auditor';

export interface ProvenanceSpan {
  span_id?: string;
  source_doc_id: string;
  page: number;
  char_start: number;
  char_end: number;
  bbox?: [number, number, number, number] | null;
  text: string;
  extractor: string;
  confidence: number;
}

export interface CriterionEvidence {
  criterion: string;
  status: 'met' | 'partial' | 'gap';
  evidence: ProvenanceSpan[];
  note: string;
}

export interface Subscores {
  must_have_coverage: number;
  experience_fit: number;
  semantic_relevance: number;
  evidence_strength: number;
  nice_to_have_coverage: number;
  stuffing_penalty: number;
  injection_flag_penalty: number;
}

export interface CandidateExplanation {
  resume_id: string;
  overall_score: number;
  subscores: Subscores;
  weights: Record<string, number>;
  criteria: CriterionEvidence[];
  must_have_gaps: string[];
  model_ids_used: string[];
  index_version: string;
  scoring_config_version: string;
  trace_id?: string | null;
}

export interface RankedCandidateItem {
  rank: number;
  resume_id: string;
  display_name: string;
  years_experience: number;
  overall_score: number;
  subscores: Subscores;
  must_have_gaps: string[];
  flags: {
    has_injection: boolean;
    keyword_stuffed: boolean;
    is_scanned: boolean;
    must_have_capped: boolean;
  };
  decision_status: 'shortlisted' | 'recommended_reject' | 'pending_approval' | 'approved_reject' | 'overridden' | 'offered';
  model_ids_used: string[];
  explanation: CandidateExplanation;
}

export interface AgentTraceStep {
  step_index: number;
  state: string;
  agent_name: string;
  input_hash: string;
  output_summary: Record<string, unknown>;
  tool_calls: Array<{ tool: string; status: string; latency_ms: number }>;
  model_ids: string[];
  latency_ms: number;
  tokens: number;
  cost_usd: number;
  error?: string | null;
  created_at: string;
}

export interface ModelInfo {
  id: string;
  task: string;
  version: string;
  licence: string;
  dimensions?: number | null;
  p95_latency_ms: number | null;
  cost_per_1k_tokens?: number | null;
  fallback?: string | null;
  status: 'available' | 'fallback_active' | 'unavailable';
}

export interface ApprovalRecord {
  id: string;
  ranking_run_id: string;
  job_id: string;
  resume_id: string;
  candidate_name: string;
  proposed_action: 'reject' | 'offer';
  status: 'pending_approval' | 'approved' | 'overridden';
  reason: string;
  proposed_by: string;
  decided_by?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export interface AuditEntry {
  seq: number;
  id: string;
  actor: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  reason: string;
  model_ids: string[];
  before_state?: Record<string, unknown> | null;
  after_state?: Record<string, unknown> | null;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}
