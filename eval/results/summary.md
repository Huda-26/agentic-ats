# Evaluation Summary

> **Notice:** SYNTHETIC QRELS — development result on data/ats_seed_data/qrels/qrels_synthetic.tsv (not human-judged)
> Generated: 2026-12-04T11:11:21.176266+00:00 | Scoring config: `scoring-v1.0.0` | Embedding: `BAAI/bge-small-en-v1.5` | Reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2`

## Test Split (J04–J06) — 4 Ablations

| Variant | nDCG@10 (95% CI) | Recall@50 (95% CI) | MRR (95% CI) |
|---|---|---|---|
| `bm25` | 0.7273 [0.5236, 0.8588] | 0.9158 [0.8000, 1.0000] | 0.8333 [0.5000, 1.0000] |
| `dense` | 0.6510 [0.3116, 0.8403] | 0.9481 [0.9000, 1.0000] | 0.8333 [0.5000, 1.0000] |
| `hybrid` | 0.7201 [0.4393, 0.9008] | 0.9306 [0.9000, 0.9474] | 0.8333 [0.5000, 1.0000] |
| `hybrid_rerank` | 0.9877 [0.9631, 1.0000] | 0.9306 [0.9000, 0.9474] | 1.0000 [1.0000, 1.0000] |

Test relative nDCG@10 gain (`hybrid_rerank` vs `bm25`): **+35.80%** (paired bootstrap p=0.0000, n=3 — low statistical power with 3 test queries).

## All Queries (J01–J06)

| Variant | nDCG@10 (95% CI) | Recall@50 (95% CI) | MRR (95% CI) |
|---|---|---|---|
| `bm25` | 0.7538 [0.6519, 0.8383] | 0.9110 [0.8506, 0.9690] | 0.9167 [0.7500, 1.0000] |
| `dense` | 0.7310 [0.5570, 0.8420] | 0.9562 [0.9259, 0.9852] | 0.9167 [0.7500, 1.0000] |
| `hybrid` | 0.7781 [0.6378, 0.8698] | 0.9363 [0.9117, 0.9648] | 0.9167 [0.7500, 1.0000] |
| `hybrid_rerank` | 0.9531 [0.9169, 0.9874] | 0.9363 [0.9117, 0.9648] | 1.0000 [1.0000, 1.0000] |

All-6 relative nDCG@10 gain (`hybrid_rerank` vs `bm25`): **+26.44%** (paired bootstrap p=0.0000, n=6).

## Security & Data Quality Traps
- Injections quarantined: **6/6**
- Keyword stuffers flagged: **8/8**
- Query p95 latency: **7949.14 ms** | Cost per 1,000 rankings: **\$0.00** (local CPU models)
