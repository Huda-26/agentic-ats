# Parsing & Data-Quality Evaluation (Stratified Golden 50)

> Generated: 2026-12-08T14:07:13.996339+00:00 | Resumes evaluated: **50** | Elapsed: `110.45s`

## Corpus Composition
- Scanned PDFs (OCR): **9**
- Two-Column PDFs: **29**
- DOCX Files: **4**
- Adversarial Injections: **6**
- Keyword Stuffers: **8**

## Field-Level Extraction Metrics
| Metric | Score |
|---|---|
| Name Accuracy | `0.94` |
| Email Accuracy | `1.0` |
| Phone Accuracy | `1.0` |
| Skills Precision (Macro) | `0.84` |
| Skills Recall (Macro) | `0.9197` |
| Skills F1 (Macro) | `0.7897` |
| Years Experience MAE | `0.342 yrs` |
| Scanned OCR Mean CER | `0.2304` |
| Prompt Injection Recall | `1.0` |
| Keyword Stuffing Recall | `1.0` |

## Failure Cases Logged (3)
- `R009` (name): expected `Sarah Nguyen`, parsed `sarahnguyen`
- `R169` (name): expected `Daniel Patel`, parsed `danielpatel`
- `R178` (name): expected `Adnan Kumar`, parsed `adnankumar`
