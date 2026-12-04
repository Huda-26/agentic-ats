from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from rank_bm25 import BM25Okapi


TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#./-]*")


def tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in TOKEN_RE.findall(text)]


class BM25Index:
    def __init__(self, version: str = "bm25-v1.0.0") -> None:
        self.version = version
        self.built_at = datetime.now(timezone.utc).isoformat()
        self.doc_ids: list[str] = []
        self.corpus_tokens: list[list[str]] = []
        self._bm25: BM25Okapi | None = None

    def build(self, docs: Iterable[tuple[str, str]]) -> None:
        self.doc_ids = []
        self.corpus_tokens = []
        for doc_id, text in docs:
            self.doc_ids.append(doc_id)
            self.corpus_tokens.append(tokenize(text))
        self._bm25 = BM25Okapi(self.corpus_tokens) if self.corpus_tokens else None
        self.built_at = datetime.now(timezone.utc).isoformat()

    def search(self, query: str, top_k: int = 80, allowed_ids: set[str] | None = None) -> list[tuple[str, float]]:
        if not self._bm25 or not self.doc_ids:
            return []
        q_tokens = tokenize(query)
        scores = self._bm25.get_scores(q_tokens)
        scored = []
        for doc_id, sc in zip(self.doc_ids, scores):
            if allowed_ids is not None and doc_id not in allowed_ids:
                continue
            scored.append((doc_id, float(sc)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "built_at": self.built_at,
            "doc_ids": self.doc_ids,
            "corpus_tokens": self.corpus_tokens,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        payload = json.loads(path.read_text(encoding="utf-8"))
        idx = cls(version=payload.get("version", "bm25-v1.0.0"))
        idx.built_at = payload.get("built_at", idx.built_at)
        idx.doc_ids = payload.get("doc_ids", [])
        idx.corpus_tokens = payload.get("corpus_tokens", [])
        idx._bm25 = BM25Okapi(idx.corpus_tokens) if idx.corpus_tokens else None
        return idx
