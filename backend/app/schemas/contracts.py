from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


class ProvenanceSpan(BaseModel):
    span_id: str | None = None
    source_doc_id: str
    page: int = 1
    char_start: int
    char_end: int
    bbox: list[float] | None = None
    text: str
    extractor: str = "pymupdf"
    confidence: float = 1.0


class ExtractedField(BaseModel):
    value: Any
    source_doc_id: str
    page: int = 1
    char_start: int = 0
    char_end: int = 0
    bbox: list[float] | None = None
    extractor: str
    confidence: float = 1.0


class Subscores(BaseModel):
    must_have_coverage: float = Field(ge=0.0, le=1.0)
    experience_fit: float = Field(ge=0.0, le=1.0)
    semantic_relevance: float = Field(ge=0.0, le=1.0)
    evidence_strength: float = Field(ge=0.0, le=1.0)
    nice_to_have_coverage: float = Field(ge=0.0, le=1.0)
    stuffing_penalty: float = Field(ge=0.0, le=1.0)
    injection_flag_penalty: float = Field(ge=0.0, le=1.0)


class CriterionEvidence(BaseModel):
    criterion: str
    status: Literal["met", "partial", "gap"]
    evidence: list[ProvenanceSpan] = Field(default_factory=list)
    note: str = ""


class CandidateExplanation(BaseModel):
    resume_id: str
    overall_score: float
    subscores: Subscores
    weights: dict[str, float]
    criteria: list[CriterionEvidence]
    must_have_gaps: list[str]
    model_ids_used: list[str]
    index_version: str
    scoring_config_version: str
    trace_id: str | None = None


class CandidateFlags(BaseModel):
    has_injection: bool = False
    keyword_stuffed: bool = False
    is_scanned: bool = False
    must_have_capped: bool = False


class RankedCandidateItem(BaseModel):
    rank: int
    resume_id: str
    display_name: str
    years_experience: float
    overall_score: float
    subscores: Subscores
    must_have_gaps: list[str]
    flags: CandidateFlags
    decision_status: str = "shortlisted"
    model_ids_used: list[str]
    explanation: CandidateExplanation


class ModelInfo(BaseModel):
    id: str
    task: str
    version: str
    licence: str
    dimensions: int | None = None
    p95_latency_ms: float | None = None
    cost_per_1k_tokens: float | None = None
    fallback: str | None = None
    status: Literal["available", "fallback_active", "unavailable"]


class ModelCard(BaseModel):
    id: str
    task: str
    version: str
    licence: str
    training_data_summary: str
    evaluation_numbers: dict[str, Any] = Field(default_factory=dict)
    known_limits: list[str] = Field(default_factory=list)
    owner: str
    markdown: str


class AgentTraceStepOut(BaseModel):
    step_index: int
    state: str
    agent_name: str
    input_hash: str
    output_summary: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    model_ids: list[str]
    latency_ms: float
    tokens: int
    cost_usd: float
    error: str | None = None
    created_at: datetime
