from __future__ import annotations

import json
import pickle
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import faiss
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize


_ST_CACHE: dict[str, Any] = {}


class DenseEmbedder:
    """Wraps Hugging Face BAAI/bge-small-en-v1.5 with deterministic offline TF-IDF+SVD fallback."""

    def __init__(
        self,
        model_id: str = "BAAI/bge-small-en-v1.5",
        fallback_model_id: str = "tfidf-svd-256-local",
        cache_dir: Path | None = None,
        use_fallback: bool = False,
    ) -> None:
        self.primary_model_id = model_id
        self.fallback_model_id = fallback_model_id
        self.cache_dir = cache_dir
        self.use_fallback = use_fallback
        self._st_model: Any = None
        self._tfidf: TfidfVectorizer | None = None
        self._svd: TruncatedSVD | None = None
        self.active_model_id = fallback_model_id if use_fallback else model_id
        self.dimensions: int = 256 if use_fallback else 384
        self.last_latency_ms: float | None = None
        self.status: str = "fallback_active" if use_fallback else "available"

    def _try_load_st(self) -> bool:
        if self.use_fallback:
            return False
        if self._st_model is not None:
            return True
        if self.primary_model_id in _ST_CACHE:
            self._st_model = _ST_CACHE[self.primary_model_id]
            self.active_model_id = self.primary_model_id
            self.dimensions = int(self._st_model.get_embedding_dimension() or 384)
            self.status = "available"
            return True
        try:
            from sentence_transformers import SentenceTransformer

            kwargs: dict[str, Any] = {"local_files_only": True}
            if self.cache_dir:
                kwargs["cache_folder"] = str(self.cache_dir)
            try:
                self._st_model = SentenceTransformer(self.primary_model_id, **kwargs)
            except Exception:
                self._st_model = SentenceTransformer(self.primary_model_id, local_files_only=True)
            _ST_CACHE[self.primary_model_id] = self._st_model
            self.active_model_id = self.primary_model_id
            self.dimensions = int(self._st_model.get_embedding_dimension() or 384)
            self.status = "available"
            return True
        except Exception:
            self.active_model_id = self.fallback_model_id
            self.status = "fallback_active"
            return False

    def fit_fallback(self, texts: list[str]) -> None:
        self._tfidf = TfidfVectorizer(max_features=4096, ngram_range=(1, 2), sublinear_tf=True)
        mat = self._tfidf.fit_transform(texts)
        n_comp = min(256, max(2, min(mat.shape[0] - 1, mat.shape[1] - 1)))
        self._svd = TruncatedSVD(n_components=n_comp, random_state=2026)
        self._svd.fit(mat)
        self.dimensions = n_comp

    def encode(self, texts: list[str]) -> np.ndarray:
        t0 = time.perf_counter()
        if not texts:
            return np.zeros((0, self.dimensions), dtype=np.float32)

        if self._try_load_st():
            vecs = self._st_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            arr = np.asarray(vecs, dtype=np.float32)
            self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return arr

        # Fallback: TF-IDF + SVD
        if self._tfidf is None or self._svd is None:
            self.fit_fallback(texts)
        mat = self._tfidf.transform(texts)
        proj = self._svd.transform(mat)
        arr = normalize(proj, norm="l2").astype(np.float32)
        self.dimensions = arr.shape[1]
        self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return arr


class DenseIndex:
    """FAISS IndexFlatIP vector index over L2-normalized Hugging Face / TF-IDF embeddings."""

    vector_engine: str = "faiss-IndexFlatIP"

    def __init__(self, embedder: DenseEmbedder, version: str = "faiss-dense-v1.0.0") -> None:
        self.embedder = embedder
        self.version = version
        self.vector_engine = DenseIndex.vector_engine
        self.built_at = datetime.now(timezone.utc).isoformat()
        self.doc_ids: list[str] = []
        self.embeddings: np.ndarray = np.zeros((0, embedder.dimensions), dtype=np.float32)
        self.model_id: str = embedder.active_model_id
        self._faiss_index: faiss.IndexFlatIP = faiss.IndexFlatIP(embedder.dimensions)

    def _rebuild_faiss_index(self) -> None:
        dim = int(self.embeddings.shape[1]) if (self.embeddings.ndim == 2 and self.embeddings.shape[1] > 0) else self.embedder.dimensions
        idx = faiss.IndexFlatIP(dim)
        if self.embeddings.ndim == 2 and self.embeddings.shape[0] > 0:
            vecs = np.ascontiguousarray(self.embeddings, dtype=np.float32)
            idx.add(vecs)
        self._faiss_index = idx

    def build(self, docs: Iterable[tuple[str, str]]) -> None:
        items = list(docs)
        self.doc_ids = [d[0] for d in items]
        texts = [d[1] for d in items]
        if not texts:
            self.embeddings = np.zeros((0, self.embedder.dimensions), dtype=np.float32)
            self._rebuild_faiss_index()
            return
        if not self.embedder._try_load_st():
            self.embedder.fit_fallback(texts)
        self.embeddings = self.embedder.encode(texts)
        self.model_id = self.embedder.active_model_id
        self.built_at = datetime.now(timezone.utc).isoformat()
        self._rebuild_faiss_index()

    def sync_incremental(self, docs: Iterable[tuple[str, str]]) -> bool:
        """Incrementally add new docs and prune deleted docs cleanly in FAISS without full re-encoding."""
        docs_list = list(docs)
        target_map = dict(docs_list)
        target_ids = set(target_map.keys())
        existing_ids = set(self.doc_ids)

        if target_ids == existing_ids:
            return False

        if not self.doc_ids or not self.embedder._try_load_st():
            self.build(docs_list)
            return True

        keep_indices = [i for i, did in enumerate(self.doc_ids) if did in target_ids]
        kept_ids = [self.doc_ids[i] for i in keep_indices]
        kept_vecs = self.embeddings[keep_indices] if keep_indices else np.zeros((0, self.embedder.dimensions), dtype=np.float32)

        new_items = [(did, txt) for did, txt in docs_list if did not in existing_ids]
        if new_items:
            new_vecs = self.embedder.encode([txt for _, txt in new_items])
            self.doc_ids = kept_ids + [did for did, _ in new_items]
            self.embeddings = np.vstack([kept_vecs, new_vecs]) if kept_vecs.shape[0] > 0 else new_vecs
        else:
            self.doc_ids = kept_ids
            self.embeddings = kept_vecs

        self.built_at = datetime.now(timezone.utc).isoformat()
        self._rebuild_faiss_index()
        return True

    def search(self, query: str, top_k: int = 80, allowed_ids: set[str] | None = None) -> list[tuple[str, float]]:
        if not self.doc_ids or self._faiss_index.ntotal == 0:
            return []
        q_vec = np.ascontiguousarray(self.embedder.encode([query]), dtype=np.float32)
        search_k = len(self.doc_ids)
        scores, indices = self._faiss_index.search(q_vec, search_k)
        scored: list[tuple[str, float]] = []
        for idx, sc in zip(indices[0], scores[0]):
            if idx < 0 or idx >= len(self.doc_ids):
                continue
            doc_id = self.doc_ids[idx]
            if allowed_ids is not None and doc_id not in allowed_ids:
                continue
            scored.append((doc_id, float(sc)))
            if len(scored) >= top_k:
                break
        return scored

    def save(self, dir_path: Path) -> None:
        dir_path.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._faiss_index, str(dir_path / "dense.faiss"))
        np.savez_compressed(dir_path / "dense_embeddings.npz", embeddings=self.embeddings)
        meta = {
            "version": self.version,
            "vector_engine": self.vector_engine,
            "model_id": self.model_id,
            "dimensions": int(self.embeddings.shape[1]) if self.embeddings.ndim == 2 else self.embedder.dimensions,
            "ntotal": int(self._faiss_index.ntotal),
            "built_at": self.built_at,
            "doc_ids": self.doc_ids,
        }
        (dir_path / "dense_meta.json").write_text(json.dumps(meta), encoding="utf-8")
        if self.embedder._tfidf is not None and self.embedder._svd is not None:
            with open(dir_path / "fallback_proj.pkl", "wb") as f:
                pickle.dump({"tfidf": self.embedder._tfidf, "svd": self.embedder._svd}, f)

    @classmethod
    def load(cls, dir_path: Path, embedder: DenseEmbedder) -> "DenseIndex":
        meta = json.loads((dir_path / "dense_meta.json").read_text(encoding="utf-8"))
        idx = cls(embedder=embedder, version=meta.get("version", "faiss-dense-v1.0.0"))
        idx.built_at = meta.get("built_at", idx.built_at)
        idx.doc_ids = meta.get("doc_ids", [])
        idx.model_id = meta.get("model_id", embedder.active_model_id)
        npz = np.load(dir_path / "dense_embeddings.npz")
        idx.embeddings = npz["embeddings"]
        faiss_path = dir_path / "dense.faiss"
        if faiss_path.exists():
            idx._faiss_index = faiss.read_index(str(faiss_path))
        else:
            idx._rebuild_faiss_index()
        fb_path = dir_path / "fallback_proj.pkl"
        if fb_path.exists():
            with open(fb_path, "rb") as f:
                fb = pickle.load(f)
            embedder._tfidf = fb["tfidf"]
            embedder._svd = fb["svd"]
        return idx
