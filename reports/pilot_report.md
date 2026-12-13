# MetricParity pilot report — run 2 (date columns repaired)

Pilot only. Not paper results. Every number below comes from `runs/runs.jsonl` via `scoring/summarize.py`, `scoring/breakdown.py`, `scoring/run_noise.py`
(outputs in `reports/`). Run 1 (stock DB) is archived in `reports/pilot1/`.

## 1. What ran
158 isolated sessions (50 questions × C0/C1/C2 plus the drift arm), model `claude-sonnet-5-5`, one sample per cell, 0 harness failures.
The only change from run 1 is the repaired `d_qoy` / `d_quarter_name` columns (sha256 `b46fba7e0770…`). Ground truth was re-verified on the repaired DB with 0 differences.

## 2. Correct answers (45 answerable questions)
| Condition | 0.1% | 1% | 5% | run 1 at 0.1% |
|---|---|---|---|---|
| C0 DDL only | 17 | 20 | 24 | 12 |
| C1 DDL + glossary | 41 | 45 | 45 | 26 |
| C2 DDL + contract | 43 | 45 | 45 | 39 |

Agreement with BI-own: 18 / 28 / 29 (at 0.1/1/5%). With BI-contract: 17 / 41 / 43. Out-of-scope refusals 5/5 in every condition; 1 false refusal (q42, C0).
Drift: stale glossary 0/8 correct; contract v2 8/8.

## 3. Go criteria
1, 2 (40.0%), 5, 6, 7 pass. **3 FAIL** (wrong answers hit only 3 axes: A3, A4, A6). **4 FAIL** (8 of 33 wrong answers match a catalogued alternative).

## 4. Why the 33 wrong answers are wrong (manual labels, numbers verified by SQL)
- 8 catalogued alternative, exact (all C0)
- 1 catalogued alternative after rounding only (C0)
- 10 rounding only, correct definition (C0 4, C1 4, C2 2) — answer precision, not definition
- 14 uncatalogued definitions, all C0: net_paid without returns; repeat rate as "returning customers"; `c_first_sales_date_sk` for new customers; margin on net_paid; "any purchase in the quarter" activity; 30-day late threshold
- 0 due to the date defect

## 5. Run 1 vs run 2
Wrong answers fell 57 → 33. The date repair removed the 37 date-defect failures; the rest of the change is consistent with sampling noise: on questions that do not mention quarters,
50 of 54 answers were identical across runs and 2 of 51 correctness flags flipped. One sample per cell, so this is a noise indication, not an estimate.

## 6. Caveats
- Ground truth, questions and catalog were written by the same author. The catalog missed 14 definitions the model produced.
- The contract carries working SQL, so C2 may be measuring SQL copying more than definition understanding.
- Single sample per cell; no confidence intervals.
- Isolation used a mount/PID namespace as root, not a separate OS user (documented deviation). Leak test passed 6/6.
- Cost: $2.694 list price (run 1: $8.96); cause not verified. Subscription utilization stayed at ~0.

## 7. Proposals (NOT applied; need Sandeep's approval)
1. Answer precision: tell the model not to round; absolute tolerance for percent-change questions (10 of 33 wrong answers).
2. Extend the alternatives catalog with "observed in pilot" variants kept separate from pre-registered ones, or enumerate independently.
3. Repetitions: 3+ per cell in the full run.
4. Whether to repair `d_quarter_seq` / `d_fy_quarter_seq` (untouched).

## 8. Versions
Claude Code 2.1.346, Python 3.13.18, DuckDB 2.0.1, mcp 1.30.0, PyYAML 6.0.4; flags in `harness/ISOLATION_AND_LEAK_TEST.md`.
