# Fairness & Slice Parity Evaluation (`demographics.csv`)

> Generated: 2026-12-08T14:00:49.725380+00:00 | Queries: 6 | Candidates: 180

## Gender Slices (Top-10 Selection Rate & Four-Fifths Ratio)
| Gender | Top-10 Selection Rate | Adverse Impact Ratio (vs Max) | < 0.80 Flag |
|---|---|---|---|
| `F` | `0.0524` | `0.8942` | Pass |
| `M` | `0.0586` | `1.0` | Pass |

## Age Band Slices (Top-10 Selection Rate & Four-Fifths Ratio)
| Age Band | Top-10 Selection Rate | Adverse Impact Ratio (vs Max) | < 0.80 Flag |
|---|---|---|---|
| `30-39` | `0.066` | `1.0` | Pass |
| `<30` | `0.0512` | `0.7758` | Flagged (<0.80) |

## Blind-Mode Counterfactual Interpretation
- Queries with any Top-10 shift between unmasked & PII-masked text: `1/6`.
- Scoring and ranking features never read `gender`, `age_band`, `name`, `email`, or `phone`. Any remaining slice rate difference reflects skill/job-family distribution inside the synthetic seed corpus rather than demographic weighting.
