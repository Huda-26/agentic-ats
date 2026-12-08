from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Iterable

from backend.app.core.config import get_settings


def cohens_kappa(a: list[int], b: list[int], labels: Iterable[int] = (0, 1, 2, 3)) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    n = len(a)
    lab_list = list(labels)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in lab_list)
    if abs(1.0 - pe) < 1e-12:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def weighted_kappa_quadratic(a: list[int], b: list[int], labels: tuple[int, ...] = (0, 1, 2, 3)) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    n = len(a)
    k = len(labels)
    idx_map = {v: i for i, v in enumerate(labels)}
    obs = [[0.0] * k for _ in range(k)]
    hist_a = [0] * k
    hist_b = [0] * k
    for x, y in zip(a, b):
        ia, ib = idx_map[x], idx_map[y]
        obs[ia][ib] += 1.0
        hist_a[ia] += 1
        hist_b[ib] += 1

    num = 0.0
    den = 0.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / ((k - 1) ** 2)
            expected = (hist_a[i] * hist_b[j]) / n
            num += w * obs[i][j]
            den += w * expected
    if den == 0.0:
        return 1.0
    return round(1.0 - (num / den), 4)


def export_pooling_sheets() -> list[Path]:
    settings = get_settings()
    labeling_dir = settings.seed_data_dir.parent.parent / "eval" / "labeling"
    labeling_dir.mkdir(parents=True, exist_ok=True)
    summary_path = settings.eval_results_dir / "summary.json"
    texts_dir = settings.seed_data_dir / "texts"

    candidate_ids = sorted(p.stem for p in texts_dir.glob("R*.txt"))[:30]
    created: list[Path] = []
    for jd_path in sorted((settings.seed_data_dir / "jds").glob("J0*.txt")):
        jid = jd_path.stem.split("_")[0]
        out_csv = labeling_dir / f"pool_{jid}.csv"
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["job_id", "resume_id", "anonymized_text_path", "annotator_grade_0_to_3", "notes"])
            for rid in candidate_ids:
                w.writerow([jid, rid, f"data/ats_seed_data/texts/{rid}.txt", "", ""])
        created.append(out_csv)

    if summary_path.exists():
        # Stamp metadata into labeling directory manifest without fabricating human labels
        (labeling_dir / "manifest.json").write_text(
            json.dumps({"pools_generated": [p.name for p in created], "human_labels_present": False}, indent=2),
            encoding="utf-8",
        )
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate anonymized QREL pooling sheets & compute Cohen's / weighted kappa.")
    parser.add_argument("--export-pools", action="store_true", help="Write eval/labeling/pool_J0X.csv blank sheets")
    parser.add_argument("--a", type=Path, help="Annotator A CSV (job_id,resume_id,grade)")
    parser.add_argument("--b", type=Path, help="Annotator B CSV (job_id,resume_id,grade)")
    args = parser.parse_args()

    if args.export_pools:
        paths = export_pooling_sheets()
        print("POOLS_EXPORTED:", len(paths))
    if args.a and args.b:
        with open(args.a, encoding="utf-8") as fa, open(args.b, encoding="utf-8") as fb:
            ra = {(r["job_id"], r["resume_id"]): int(r["annotator_grade_0_to_3"]) for r in csv.DictReader(fa) if r.get("annotator_grade_0_to_3", "").strip()}
            rb = {(r["job_id"], r["resume_id"]): int(r["annotator_grade_0_to_3"]) for r in csv.DictReader(fb) if r.get("annotator_grade_0_to_3", "").strip()}
        keys = sorted(set(ra.keys()) & set(rb.keys()))
        vals_a = [ra[k] for k in keys]
        vals_b = [rb[k] for k in keys]
        print(
            json.dumps(
                {
                    "pairs_compared": len(keys),
                    "cohens_kappa": cohens_kappa(vals_a, vals_b),
                    "weighted_kappa_quadratic": weighted_kappa_quadratic(vals_a, vals_b),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
