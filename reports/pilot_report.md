# MetricParity pilot report — run 3 (do-not-round line, 3 reps, quarter columns repaired)

Pilot only. Not paper results. Numbers come from `runs/runs.jsonl` via `scoring/summarize.py` and `scoring/breakdown_run3.py` (outputs in `reports/pilot_tables.json`, `reports/run3_breakdown.json`).
Earlier runs: `reports/pilot1/` (stock DB), `reports/pilot2/` (date_dim quarter labels repaired).

## 1. What changed from run 2 (only these)
Added prompt line "Do not round…"; 3 repetitions per cell; `d_quarter_seq` / `d_fy_quarter_seq` repaired (the quarter-seq columns are not used by any question). 474 sessions, 0 harness failures.

## 2. Correct answers (45 answerable questions × 3 reps = 135 per condition)
| Condition | 0.1% | 1% | 5% | agrees BI-own | agrees BI-contract |
|---|---|---|---|---|---|
| C0 DDL only | 64 | 71 | 77 | 64 | 64 |
| C1 DDL + glossary | 133 | 133 | 135 | 90 | 133 |
| C2 DDL + contract | 135 | 135 | 135 | 90 | 135 |

Run 2 (1 rep, out of 45) for reference at 0.1%: C0 17, C1 41, C2 43. Out-of-scope refusals 15/15 in every condition. False refusals on answerable questions: C0 5, C1 0, C2 0.
Replicate stability (per question×condition cell of 3): C0 20 all-correct, 23 all-wrong, 2 mixed; C1 44/0/1; C2 45/0/0.

## 3. Drift (8 questions × 3 reps)
Contract v2: 24/24 correct. Stale glossary: 3/24 correct — all three are q45, where the v1 and v2 answers differ by 0.055%, inside the 0.1% tolerance (-0.05465 vs -0.05462). So q45 does not discriminate stale from current; excluding it, stale is 0/21.

## 4. Go criteria
1, 2 (47.4%), 5, 6, 7 pass. **3 FAIL** (wrong answers hit only A3, A4, A6). **4 FAIL** (26 of 68 wrong answers match a catalogued alternative).

## 5. The 68 wrong answers
66 are C0 and 2 are C1 (q08 reps 1 and 3, value -0.243 vs expected -0.2475, about 1.8% off; its stated definition reads like the canonical one; not diagnosed). C2: none.
Catalogued (26): net_paid AOV 11, return-period return rate 7, net-profit margin 4, 365-day active 4.
Uncatalogued (40, C0 only; labels from each answer's own definition_used, not SQL-verified this run): net_paid without returns 12, late > 30 days 7, active = any purchase in the quarter 6,
return rate on units 5, new customers from c_first_sales_date_sk 7 (4 + 3 variant), margin on net_paid minus wholesale cost 2, AOV order-count variant 1.
Rounding: 15 of the 68 wrong answers are within 5% of expected and 7 within 1% (q08 C1, q17, q18, q38, q41 runs). I did not check whether any is a pure rounding artefact; the near-misses I read (q17, q38, q41) used different definitions, not rounded values.

## 6. Run 2 → run 3
C1 and C2 rose to 133/135 and 135/135 correct; C0 correct rose from 37.8% (17/45) to 47.4% (64/135). Part of the C0 change may be sampling: run 2 was one sample per cell and the run-2 noise check on non-quarter questions found 2 of 51 correctness flips.
The effect of the prompt line alone cannot be separated from the quarter-seq repair, but no question uses the quarter-seq columns.

## 7. Caveats
Same author wrote ground truth, questions and catalog. Contract carries working SQL, so C2 may measure SQL reuse. Isolation by namespace as root (documented deviation); leak test passed 6/6 earlier and was not re-run.
Cost: $16.11 list price for 474 sessions, avg $0.034 (run 2: $2.69 for 158, $0.017); cause of the per-run difference not verified. Subscription utilisation unchanged (five_hour 0, seven_day 0.03).

## 8. Proposals (NOT applied; need approval)
1. Replace or re-parameterise q45 (v1 and v2 answers within tolerance) so it can detect staleness.
2. Catalog: add the observed uncatalogued definitions as a separate "observed" set, or enumerate independently (criteria 3 and 4 fail because the C0 failures are mostly definitions not in the catalog).
3. Diagnose the q08 C1 wrong answers.
4. Add a relative-vs-absolute tolerance rule for percent-change questions with tiny bases (q08, q45).
Versions: Claude Code 2.1.346, Python 3.13.18, DuckDB 2.0.1, mcp 1.30.0, PyYAML 6.0.4.
