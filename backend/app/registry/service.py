from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.db.models import ModelInvocation
from backend.app.schemas.contracts import ModelCard, ModelInfo


MODEL_CARDS_DIR = PROJECT_ROOT / "docs" / "model_cards"


@dataclass(frozen=True)
class ModelSpec:
    id: str
    task: str
    version: str
    licence: str
    dimensions: int | None
    cost_per_1k_tokens: float | None
    fallback: str | None
    training_data_summary: str
    known_limits: list[str]
    owner: str
    card_filename: str


REGISTERED_MODELS: list[ModelSpec] = [
    ModelSpec(
        id="BAAI/bge-small-en-v1.5",
        task="embedding",
        version="1.5",
        licence="MIT",
        dimensions=384,
        cost_per_1k_tokens=0.0,
        fallback="tfidf-svd-256-local",
        training_data_summary="Hugging Face Transformers embedding model (BAAI RetroMAE + contrastive pairs across ~200M English retrieval pairs).",
        known_limits=[
            "512-token context limit truncates very long resumes unless sectioned.",
            "Exact rare acronyms (e.g. dbt, k8s) rely on BM25 fusion.",
        ],
        owner="ATS Retrieval Team",
        card_filename="bge_small_en.md",
    ),
    ModelSpec(
        id="tfidf-svd-256-local",
        task="embedding_fallback",
        version="1.0",
        licence="BSD-3-Clause (scikit-learn)",
        dimensions=256,
        cost_per_1k_tokens=0.0,
        fallback=None,
        training_data_summary="Unsupervised TF-IDF + TruncatedSVD fit locally on the active resume corpus.",
        known_limits=[
            "Cannot capture deep paraphrases without lexical overlap.",
            "Projection must be refit when corpus vocabulary shifts substantially.",
        ],
        owner="ATS Retrieval Team",
        card_filename="tfidf_svd_fallback.md",
    ),
    ModelSpec(
        id="cross-encoder/ms-marco-MiniLM-L-6-v2",
        task="reranker",
        version="2.0",
        licence="Apache-2.0",
        dimensions=None,
        cost_per_1k_tokens=0.0,
        fallback="deterministic-feature-reranker-v1",
        training_data_summary="Hugging Face cross-encoder reranker fine-tuned on MS MARCO passage ranking dataset (500k+ query-passage pairs).",
        known_limits=[
            "Trained on web search passages rather than structured resumes; runs only on top-50.",
            "Sensitive to text truncation at 512 tokens.",
        ],
        owner="ATS Ranking Team",
        card_filename="ms_marco_minilm_reranker.md",
    ),
    ModelSpec(
        id="deterministic-feature-reranker-v1",
        task="reranker_fallback",
        version="1.0",
        licence="MIT (in-house)",
        dimensions=None,
        cost_per_1k_tokens=0.0,
        fallback=None,
        training_data_summary="No external training data; combines TF-IDF cosine similarity and normalized RRF.",
        known_limits=[
            "No cross-attention interaction between JD requirements and resume bullets.",
        ],
        owner="ATS Ranking Team",
        card_filename="deterministic_reranker_fallback.md",
    ),
    ModelSpec(
        id="rapidocr-onnxruntime",
        task="ocr",
        version="1.3",
        licence="Apache-2.0",
        dimensions=None,
        cost_per_1k_tokens=0.0,
        fallback=None,
        training_data_summary="PP-OCRv4 ONNX detection + angle classification + recognition models.",
        known_limits=[
            "Character error rate rises on heavy Gaussian blur or >5 degree skew.",
            "No layout-column segmentation inside OCR fallback (single-column assumed).",
        ],
        owner="ATS Ingestion Team",
        card_filename="rapidocr.md",
    ),
    ModelSpec(
        id="deterministic-rubric-scorer-v1",
        task="rubric_judge",
        version="1.0",
        licence="MIT (in-house)",
        dimensions=None,
        cost_per_1k_tokens=0.0,
        fallback=None,
        training_data_summary="Rule-based decomposed scorer using YAML skill taxonomy and config/scoring.yaml weights.",
        known_limits=[
            "Requires taxonomy aliases/paraphrases to be maintained for emerging tools.",
            "Does not perform open-ended subjective reasoning (intentional for reproducibility).",
        ],
        owner="ATS Scoring Team",
        card_filename="deterministic_rubric_scorer.md",
    ),
    ModelSpec(
        id="deterministic-template-llm-v1",
        task="generative_agent_fallback",
        version="1.0",
        licence="MIT (in-house)",
        dimensions=None,
        cost_per_1k_tokens=0.0,
        fallback=None,
        training_data_summary="Deterministic grounded template generator for InterviewerAgent, RecruiterBriefAgent, and JDAdvisorAgent.",
        known_limits=[
            "Produces structured deterministic prose when no Ollama/Gemini/OpenAI provider is configured.",
            "Restricted strictly to verified evidence spans (never reads quarantined text).",
        ],
        owner="ATS Agents Team",
        card_filename="llm_router.md",
    ),
]

SPEC_BY_ID: dict[str, ModelSpec] = {s.id: s for s in REGISTERED_MODELS}


def log_model_invocation(
    db: Session,
    *,
    model_id: str,
    task: str,
    latency_ms: float,
    tokens: int = 0,
    cost_usd: float = 0.0,
    status: str = "ok",
) -> None:
    row = ModelInvocation(
        id=f"mi_{uuid.uuid4().hex[:16]}",
        model_id=model_id,
        task=task,
        latency_ms=float(latency_ms),
        tokens=int(tokens),
        cost_usd=float(cost_usd),
        status=status,
    )
    db.add(row)
    db.flush()


def _rolling_p95(db: Session, model_id: str, window: int = 200) -> float | None:
    rows = db.execute(
        select(ModelInvocation.latency_ms)
        .where(ModelInvocation.model_id == model_id)
        .order_by(ModelInvocation.created_at.desc())
        .limit(window)
    ).scalars().all()
    if not rows:
        return None
    return round(float(np.percentile(np.array(rows, dtype=np.float64), 95)), 2)


def _check_hf_cached(model_id: str) -> bool:
    settings = get_settings()
    if settings.use_fallback_models:
        return False
    # Check local cache_dir or HuggingFace hub cache without making network calls
    try:
        from huggingface_hub import try_to_load_from_cache

        for root in [settings.models_cache_dir, None]:
            kwargs = {"cache_dir": str(root)} if root else {}
            res = try_to_load_from_cache(repo_id=model_id, filename="config.json", **kwargs)
            if isinstance(res, str) and Path(res).exists():
                return True
            # SentenceTransformer stores modules.json or config.json inside models--<org>--<name>
        slug = f"models--{model_id.replace('/', '--')}"
        for base in [settings.models_cache_dir, Path.home() / ".cache" / "huggingface" / "hub"]:
            if (base / slug).exists():
                return True
    except Exception:
        pass
    return False


def list_models(db: Session) -> list[ModelInfo]:
    settings = get_settings()
    out: list[ModelInfo] = []
    for spec in REGISTERED_MODELS:
        p95 = _rolling_p95(db, spec.id)
        if spec.id in ("BAAI/bge-small-en-v1.5", "cross-encoder/ms-marco-MiniLM-L-6-v2"):
            if settings.use_fallback_models:
                status = "fallback_active"
            elif _check_hf_cached(spec.id):
                status = "available"
            else:
                status = "unavailable"
        else:
            status = "available"

        out.append(
            ModelInfo(
                id=spec.id,
                task=spec.task,
                version=spec.version,
                licence=spec.licence,
                dimensions=spec.dimensions,
                p95_latency_ms=p95,
                cost_per_1k_tokens=spec.cost_per_1k_tokens,
                fallback=spec.fallback,
                status=status,  # type: ignore[arg-type]
            )
        )
    return out


def get_model_card(db: Session, model_id: str) -> ModelCard | None:
    spec = SPEC_BY_ID.get(model_id)
    if not spec:
        return None
    card_path = MODEL_CARDS_DIR / spec.card_filename
    md = card_path.read_text(encoding="utf-8") if card_path.exists() else f"# Model Card: {spec.id}\n"
    p95 = _rolling_p95(db, spec.id)
    return ModelCard(
        id=spec.id,
        task=spec.task,
        version=spec.version,
        licence=spec.licence,
        training_data_summary=spec.training_data_summary,
        evaluation_numbers={"measured_p95_latency_ms": p95},
        known_limits=spec.known_limits,
        owner=spec.owner,
        markdown=md,
    )
