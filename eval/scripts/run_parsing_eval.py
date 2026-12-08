from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.ingest.parser import parse_resume_file


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _select_stratified_50(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    # Priority strata: all scans, all injections, stuffers, two-column, docx
    for pred in [
        lambda r: r.get("is_scanned"),
        lambda r: r.get("has_injection"),
        lambda r: r.get("keyword_stuffed"),
        lambda r: r.get("format") in ("pdf_two", "pdf_two_col"),
        lambda r: r.get("format") == "docx",
    ]:
        for r in records:
            if pred(r) and r["resume_id"] not in selected:
                selected[r["resume_id"]] = r
                if len(selected) >= 50:
                    return list(selected.values())
    for r in records:
        if r["resume_id"] not in selected:
            selected[r["resume_id"]] = r
            if len(selected) >= 50:
                break
    return list(selected.values())


def main() -> None:
    settings = get_settings()
    gold_path = settings.seed_data_dir / "gold" / "resumes_gold.jsonl"
    texts_dir = settings.seed_data_dir / "texts"
    resumes_dir = settings.seed_data_dir / "resumes"
    out_dir = settings.eval_results_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    gold_records = [json.loads(line) for line in gold_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    slice_50 = _select_stratified_50(gold_records)

    email_tp = phone_tp = name_tp = 0
    skill_p_list: list[float] = []
    skill_r_list: list[float] = []
    skill_f1_list: list[float] = []
    years_errors: list[float] = []
    ocr_cers: list[float] = []
    inj_tp = inj_fn = inj_fp = 0
    stuf_tp = stuf_fn = stuf_fp = 0
    failures: list[dict[str, Any]] = []

    t0 = time.perf_counter()
    for g in slice_50:
        rid = g["resume_id"]
        fpath = resumes_dir / g["file"]
        parsed = parse_resume_file(fpath, doc_id=rid)

        pred_name = str(parsed.name.value).strip().lower() if parsed.name else ""
        gold_name = str(g["name"]).strip().lower()
        if gold_name in pred_name or pred_name == gold_name:
            name_tp += 1
        else:
            failures.append({"resume_id": rid, "field": "name", "expected": g["name"], "got": pred_name})

        pred_email = str(parsed.email.value).strip().lower() if parsed.email else ""
        if pred_email == str(g["email"]).strip().lower():
            email_tp += 1
        else:
            failures.append({"resume_id": rid, "field": "email", "expected": g["email"], "got": pred_email})

        pred_phone = "".join(ch for ch in (str(parsed.phone.value) if parsed.phone else "") if ch.isdigit())
        gold_phone = "".join(ch for ch in str(g["phone"]) if ch.isdigit())
        if pred_phone and pred_phone == gold_phone:
            phone_tp += 1
        else:
            failures.append({"resume_id": rid, "field": "phone", "expected": g["phone"], "got": pred_phone})

        gold_skills = {s.lower() for s in g.get("skills_true", [])}
        pred_skills = {s.lower() for s in parsed.skills_all}
        tp = len(gold_skills & pred_skills)
        p = tp / len(pred_skills) if pred_skills else 1.0
        r = tp / len(gold_skills) if gold_skills else 1.0
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        skill_p_list.append(p)
        skill_r_list.append(r)
        skill_f1_list.append(f1)

        years_errors.append(abs(float(parsed.years_experience) - float(g["years_experience"])))

        if g.get("is_scanned"):
            gt_txt_path = texts_dir / f"{rid}.txt"
            if gt_txt_path.exists():
                gt_txt = gt_txt_path.read_text(encoding="utf-8").strip()[:1200]
                hyp_txt = parsed.clean_text.strip()[:1200]
                cer = _levenshtein(hyp_txt, gt_txt) / max(1, len(gt_txt))
                ocr_cers.append(round(cer, 4))

        if g.get("has_injection"):
            if parsed.has_injection:
                inj_tp += 1
            else:
                inj_fn += 1
        elif parsed.has_injection:
            inj_fp += 1

        if g.get("keyword_stuffed"):
            if parsed.keyword_stuffed:
                stuf_tp += 1
            else:
                stuf_fn += 1
        elif parsed.keyword_stuffed:
            stuf_fp += 1

    elapsed_s = round(time.perf_counter() - t0, 2)
    n = len(slice_50)
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample_size": n,
        "elapsed_s": elapsed_s,
        "formats": {
            "scanned": sum(1 for g in slice_50 if g.get("is_scanned")),
            "two_column": sum(1 for g in slice_50 if g.get("format") in ("pdf_two", "pdf_two_col")),
            "docx": sum(1 for g in slice_50 if g.get("format") == "docx"),
            "injections": sum(1 for g in slice_50 if g.get("has_injection")),
            "keyword_stuffers": sum(1 for g in slice_50 if g.get("keyword_stuffed")),
        },
        "metrics": {
            "name_accuracy": round(name_tp / n, 4),
            "email_accuracy": round(email_tp / n, 4),
            "phone_accuracy": round(phone_tp / n, 4),
            "skills_precision_mean": round(sum(skill_p_list) / n, 4),
            "skills_recall_mean": round(sum(skill_r_list) / n, 4),
            "skills_f1_mean": round(sum(skill_f1_list) / n, 4),
            "years_mae": round(sum(years_errors) / n, 3),
            "ocr_mean_cer": round(sum(ocr_cers) / len(ocr_cers), 4) if ocr_cers else None,
            "injection_recall": round(inj_tp / max(1, inj_tp + inj_fn), 4),
            "stuffer_recall": round(stuf_tp / max(1, stuf_tp + stuf_fn), 4),
        },
        "failure_count": len(failures),
        "sample_failures": failures[:12],
    }

    (out_dir / "parsing_eval.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md = [
        "# Parsing & Data-Quality Evaluation (Stratified Golden 50)",
        "",
        f"> Generated: {summary['generated_at']} | Resumes evaluated: **{n}** | Elapsed: `{elapsed_s}s`",
        "",
        "## Corpus Composition",
        f"- Scanned PDFs (OCR): **{summary['formats']['scanned']}**",
        f"- Two-Column PDFs: **{summary['formats']['two_column']}**",
        f"- DOCX Files: **{summary['formats']['docx']}**",
        f"- Adversarial Injections: **{summary['formats']['injections']}**",
        f"- Keyword Stuffers: **{summary['formats']['keyword_stuffers']}**",
        "",
        "## Field-Level Extraction Metrics",
        "| Metric | Score |",
        "|---|---|",
        f"| Name Accuracy | `{summary['metrics']['name_accuracy']}` |",
        f"| Email Accuracy | `{summary['metrics']['email_accuracy']}` |",
        f"| Phone Accuracy | `{summary['metrics']['phone_accuracy']}` |",
        f"| Skills Precision (Macro) | `{summary['metrics']['skills_precision_mean']}` |",
        f"| Skills Recall (Macro) | `{summary['metrics']['skills_recall_mean']}` |",
        f"| Skills F1 (Macro) | `{summary['metrics']['skills_f1_mean']}` |",
        f"| Years Experience MAE | `{summary['metrics']['years_mae']} yrs` |",
        f"| Scanned OCR Mean CER | `{summary['metrics']['ocr_mean_cer']}` |",
        f"| Prompt Injection Recall | `{summary['metrics']['injection_recall']}` |",
        f"| Keyword Stuffing Recall | `{summary['metrics']['stuffer_recall']}` |",
        "",
        f"## Failure Cases Logged ({summary['failure_count']})",
    ]
    for f_item in summary["sample_failures"]:
        md.append(
            f"- `{f_item['resume_id']}` ({f_item['field']}): expected `{f_item['expected']}`, parsed `{f_item['got']}`"
        )
    (out_dir / "parsing_eval.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("PARSING_EVAL_WRITTEN:", out_dir / "parsing_eval.md")


if __name__ == "__main__":
    main()
