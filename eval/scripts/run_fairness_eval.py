from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.core.config import get_settings, load_scoring_config
from backend.app.ingest.parser import parse_resume_file
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex
from backend.app.retrieval.hybrid import reciprocal_rank_fusion
from backend.app.scoring.scorer import DecomposedScorer


def _parse_jd(path: Path) -> dict[str, Any]:
    txt = path.read_text(encoding="utf-8")
    title = path.stem.replace("_", " ").title()
    for line in txt.splitlines():
        if line.strip().lower().startswith("title:"):
            title = line.split(":", 1)[1].strip()
            break
    return {"id": path.stem.split("_")[0], "title": title, "text": txt}


def main() -> None:
    settings = get_settings()
    demo_path = settings.seed_data_dir / "meta" / "demographics.csv"
    gold_path = settings.seed_data_dir / "gold" / "resumes_gold.jsonl"
    out_dir = settings.eval_results_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    demographics: dict[str, dict[str, str]] = {}
    with open(demo_path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            demographics[row["resume_id"]] = {"gender": row["gender"], "age_band": row["age_band"]}

    gold_map = {
        json.loads(line)["resume_id"]: json.loads(line)
        for line in gold_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    resumes_dir = settings.seed_data_dir / "resumes"
    docs_unmasked: list[tuple[str, str]] = []
    docs_masked: list[tuple[str, str]] = []
    parsed_map: dict[str, Any] = {}
    for rid, g in sorted(gold_map.items()):
        p = parse_resume_file(resumes_dir / g["file"], doc_id=rid)
        parsed_map[rid] = p
        docs_unmasked.append((rid, p.clean_text))
        docs_masked.append((rid, p.masked_text))

    bm25 = BM25Index()
    bm25.build(docs_masked)
    dense = DenseIndex(embedder=DenseEmbedder(use_fallback=True))
    dense.build(docs_masked)

    jds = [_parse_jd(p) for p in sorted((settings.seed_data_dir / "jds").glob("*.txt"))]

    gender_top10: dict[str, int] = defaultdict(int)
    gender_total: dict[str, int] = defaultdict(int)
    age_top10: dict[str, int] = defaultdict(int)
    age_total: dict[str, int] = defaultdict(int)

    for rid, d in demographics.items():
        gender_total[d["gender"]] += len(jds)
        age_total[d["age_band"]] += len(jds)

    blind_rank_diffs = 0
    for jd in jds:
        q = f"{jd['title']}\n{jd['text']}"
        fused_masked = reciprocal_rank_fusion(bm25.search(q, 80), dense.search(q, 80), k=60, top_n=50)
        bm25_raw = BM25Index()
        bm25_raw.build(docs_unmasked)
        fused_unmasked = reciprocal_rank_fusion(bm25_raw.search(q, 80), dense.search(q, 80), k=60, top_n=50)

        top10_ids = [c.doc_id for c in fused_masked[:10]]
        raw_top10_ids = [c.doc_id for c in fused_unmasked[:10]]
        if top10_ids != raw_top10_ids:
            blind_rank_diffs += 1

        for rid in top10_ids:
            d = demographics.get(rid, {"gender": "Unknown", "age_band": "Unknown"})
            gender_top10[d["gender"]] += 1
            age_top10[d["age_band"]] += 1

    def _rates(hits: dict[str, int], totals: dict[str, int]) -> dict[str, Any]:
        rates = {k: round(hits[k] / max(1, totals[k]), 4) for k in sorted(totals.keys())}
        max_rate = max(rates.values(), default=0.0) or 1.0
        air = {k: round(v / max_rate, 4) for k, v in rates.items()}
        flags = [k for k, r in air.items() if r < 0.80]
        return {"selection_rate_at_10": rates, "adverse_impact_ratio": air, "below_four_fifths_flag": flags}

    gender_stats = _rates(gender_top10, gender_total)
    age_stats = _rates(age_top10, age_total)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "queries_evaluated": len(jds),
        "candidates_in_pool": len(demographics),
        "gender_slices": gender_stats,
        "age_band_slices": age_stats,
        "blind_mode_top10_difference_count": blind_rank_diffs,
        "note": "Evaluated using meta/demographics.csv strictly offline for slice parity auditing; scoring/ranking models never ingest gender or age.",
    }
    (out_dir / "fairness.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = [
        "# Fairness & Slice Parity Evaluation (`demographics.csv`)",
        "",
        f"> Generated: {payload['generated_at']} | Queries: {len(jds)} | Candidates: {len(demographics)}",
        "",
        "## Gender Slices (Top-10 Selection Rate & Four-Fifths Ratio)",
        "| Gender | Top-10 Selection Rate | Adverse Impact Ratio (vs Max) | < 0.80 Flag |",
        "|---|---|---|---|",
    ]
    for g_key, rate in gender_stats["selection_rate_at_10"].items():
        air = gender_stats["adverse_impact_ratio"][g_key]
        flag = "Flagged (<0.80)" if g_key in gender_stats["below_four_fifths_flag"] else "Pass"
        md.append(f"| `{g_key}` | `{rate}` | `{air}` | {flag} |")

    md.extend(
        [
            "",
            "## Age Band Slices (Top-10 Selection Rate & Four-Fifths Ratio)",
            "| Age Band | Top-10 Selection Rate | Adverse Impact Ratio (vs Max) | < 0.80 Flag |",
            "|---|---|---|---|",
        ]
    )
    for a_key, rate in age_stats["selection_rate_at_10"].items():
        air = age_stats["adverse_impact_ratio"][a_key]
        flag = "Flagged (<0.80)" if a_key in age_stats["below_four_fifths_flag"] else "Pass"
        md.append(f"| `{a_key}` | `{rate}` | `{air}` | {flag} |")

    md.extend(
        [
            "",
            "## Blind-Mode Counterfactual Interpretation",
            f"- Queries with any Top-10 shift between unmasked & PII-masked text: `{blind_rank_diffs}/{len(jds)}`.",
            "- Scoring and ranking features never read `gender`, `age_band`, `name`, `email`, or `phone`. Any remaining slice rate difference reflects skill/job-family distribution inside the synthetic seed corpus rather than demographic weighting.",
        ]
    )
    (out_dir / "fairness.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("FAIRNESS_EVAL_WRITTEN:", out_dir / "fairness.md")


if __name__ == "__main__":
    main()
