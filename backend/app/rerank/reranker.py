from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.app.retrieval.hybrid import FusedCandidate


_CE_CACHE: dict[str, Any] = {}


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


class CrossEncoderReranker:
    """Reranks top-K candidates using a local cross-encoder with deterministic fallback."""

    def __init__(
        self,
        model_id: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        fallback_model_id: str = "deterministic-feature-reranker-v1",
        cache_dir: Path | None = None,
        use_fallback: bool = False,
    ) -> None:
        self.primary_model_id = model_id
        self.fallback_model_id = fallback_model_id
        self.cache_dir = cache_dir
        self.use_fallback = use_fallback
        self._ce_model: Any = None
        self.active_model_id = fallback_model_id if use_fallback else model_id
        self.status = "fallback_active" if use_fallback else "available"
        self.last_latency_ms: float | None = None

    def _try_load_ce(self) -> bool:
        if self.use_fallback:
            return False
        if self._ce_model is not None:
            return True
        if self.primary_model_id in _CE_CACHE:
            self._ce_model = _CE_CACHE[self.primary_model_id]
            self.active_model_id = self.primary_model_id
            self.status = "available"
            return True
        try:
            from sentence_transformers import CrossEncoder

            kwargs: dict[str, Any] = {"local_files_only": True}
            if self.cache_dir:
                kwargs["cache_folder"] = str(self.cache_dir)
            try:
                self._ce_model = CrossEncoder(self.primary_model_id, **kwargs)
            except Exception:
                self._ce_model = CrossEncoder(self.primary_model_id, local_files_only=True)
            _CE_CACHE[self.primary_model_id] = self._ce_model
            self.active_model_id = self.primary_model_id
            self.status = "available"
            return True
        except Exception:
            self.active_model_id = self.fallback_model_id
            self.status = "fallback_active"
            return False

    def rerank(
        self,
        query_text: str,
        candidates: list[FusedCandidate],
        docs_by_id: dict[str, str],
        top_k: int = 50,
    ) -> list[tuple[FusedCandidate, float]]:
        subset = candidates[:top_k]
        if not subset:
            return []

        t0 = time.perf_counter()
        if self._try_load_ce():
            pairs = [(query_text[:800], docs_by_id.get(c.doc_id, "")[:1200]) for c in subset]
            raw_scores = self._ce_model.predict(pairs, show_progress_bar=False)
            results = [(c, round(_sigmoid(float(sc)), 4)) for c, sc in zip(subset, raw_scores)]
            results.sort(key=lambda x: (-x[1], -x[0].rrf_score, x[0].doc_id))
            self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return results

        # Deterministic feature reranker fallback (TF-IDF cosine + normalized RRF)
        corpus = [docs_by_id.get(c.doc_id, "") for c in subset]
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=3000)
        mat = vec.fit_transform([query_text] + corpus)
        sims = cosine_similarity(mat[0:1], mat[1:]).flatten()
        max_rrf = max((c.rrf_score for c in subset), default=1.0) or 1.0

        results = []
        for c, sim in zip(subset, sims):
            rrf_norm = c.rrf_score / max_rrf
            score = round(min(1.0, max(0.0, 0.7 * float(sim) + 0.3 * rrf_norm)), 4)
            results.append((c, score))
        results.sort(key=lambda x: (-x[1], -x[0].rrf_score, x[0].doc_id))
        self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return results
