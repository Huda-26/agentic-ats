from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FusedCandidate:
    doc_id: str
    rrf_score: float
    bm25_rank: int | None
    bm25_score: float | None
    dense_rank: int | None
    dense_score: float | None


def reciprocal_rank_fusion(
    bm25_results: list[tuple[str, float]],
    dense_results: list[tuple[str, float]],
    k: int = 60,
    top_n: int = 50,
) -> list[FusedCandidate]:
    """Combine lexical and dense ranked lists using Reciprocal Rank Fusion (1 / (k + rank))."""
    bm25_map: dict[str, tuple[int, float]] = {
        doc_id: (rank, score) for rank, (doc_id, score) in enumerate(bm25_results, start=1)
    }
    dense_map: dict[str, tuple[int, float]] = {
        doc_id: (rank, score) for rank, (doc_id, score) in enumerate(dense_results, start=1)
    }

    all_ids = set(bm25_map.keys()) | set(dense_map.keys())
    fused: list[FusedCandidate] = []
    for doc_id in all_ids:
        score = 0.0
        b_rank, b_score = bm25_map.get(doc_id, (None, None))
        d_rank, d_score = dense_map.get(doc_id, (None, None))
        if b_rank is not None:
            score += 1.0 / (k + b_rank)
        if d_rank is not None:
            score += 1.0 / (k + d_rank)
        fused.append(
            FusedCandidate(
                doc_id=doc_id,
                rrf_score=score,
                bm25_rank=b_rank,
                bm25_score=b_score,
                dense_rank=d_rank,
                dense_score=d_score,
            )
        )

    fused.sort(key=lambda c: (-c.rrf_score, c.doc_id))
    return fused[:top_n]
