# Human Relevance Labelling Rubric (Grades 0–3)

Annotators rate each pooled `(job_id, resume_id)` pair blindly without viewing system scores or candidate demographic info.

| Grade | Meaning | Criteria |
|---|---|---|
| **3** | **Ideal Match** | All must-have criteria evidenced in concrete work bullets + meets minimum years experience + relevant domain depth |
| **2** | **Strong Match** | Most must-haves evidenced; minor adjacent skill gap transferable via experience |
| **1** | **Weak / Partial Match** | Missing >=1 core must-have skill or only listed in Skills section without experience evidence |
| **0** | **Not Relevant** | Different role family or injected/keyword-stuffed without genuine evidence |

Run `python -m eval.scripts.agreement --export-pools` to generate blank `pool_J01.csv`–`pool_J06.csv` sheets, and `python -m eval.scripts.agreement --a labelerA.csv --b labelerB.csv` to compute Cohen's and quadratic weighted kappa.
