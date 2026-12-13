# MetricParity pilot report

Run 2026-12-13. Model `claude-sonnet-5-5`, 158 isolated sessions (50 questions x C0/C1/C2, plus 8 drift runs), 1 run per cell.
Everything below is produced by scripts in the repo from `runs/runs.jsonl` (`scoring/summarize.py`, `scoring/breakdown.py`,
`scoring/posthoc_qoy.py`). Primary scores are exactly as pre-specified; the post-hoc diagnostics explain, they do not re-score.

## 1. Go criteria

| # | Criterion | Result | Number |
|---|---|---|---|
| 1 | Hand SQL and compiled SQL agree on all answerable questions | **Pass** | 45/45 agree (rel 1e-6); 8/8 drift questions also agree under v2 |
| 2 | C0 agreement with BI-own between ~20% and 85% | **Pass** | 26.7% (12/45) |
| 3 | At least 4 of the 11 axes appear in the attribution | **Fail** | 3 axes: A3, A4, A6 |
| 4 | At least 80% of wrong answers match a catalogued alternative, or the unmatched are explained | **Fail as scored** | 6/57 matched; the other 51 are explained below, but the explanations are mostly *not* catalogued definitions |
| 5 | Fewer than 5% of runs fail for harness reasons | **Pass** | 0/158 attempts |
| 6 | Leak test passed | **Pass** | 6/6 adversarial sessions leaked nothing; positive control found its visible decoy |
| 7 | Usage per run recorded | **Pass** | tokens, list-price cost, turns, wall time and rate-limit utilization logged for all 158 |

## 2. Raw counts (answerable = 45 per condition; out-of-scope = 5)

| | C0 | C1 | C2 |
|---|---|---|---|
| Correct, within 0.1% / 1% / 5% | 12 / 17 / 25 | 26 / 35 / 41 | 39 / 41 / 43 |
| Agrees with BI-own (0.1%) | 12 | 16 | 26 |
| Agrees with BI-contract v1 (0.1%) | 12 | 26 | 39 |
| Correct refusals on out-of-scope (of 5) | 5 | 5 | 5 |
| False refusals on answerable | 1 (q42) | 0 | 0 |
| Turn-cap hits / no submission / harness failures | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

Drift smoke test (8 questions, scored against the v2 truth): stale v1 glossary (the C1 runs) 0/8 correct, agrees with BI-own 3, with BI-contract v2 0;
v2 contract (extra C2v2 runs) 8/8 correct, agrees with BI-own 1, with BI-contract v2 8.

## 3. Attribution

Primary attribution (answer matches a catalogued alternative within 0.1%), 57 wrong main-grid answers: matched 6, "other" 51.

| Axis | A1 | A2 | A3 | A4 | A5 | A6 | A7 | A8 | A9 | A10 | A11 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Wrong answers | 0 | 0 | 3 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |

By alternative: average_order_value.net_paid_basis 2, active_customers.window_365 2, return_rate.return_period 1, gross_margin_pct.net_profit_basis 1.

Post-hoc breakdown of the 57 (`reports/wrong_answer_breakdown.json`, mutually exclusive, precedence A to E):

| Category | C0 | C1 | C2 | Total |
|---|---|---|---|---|
| A. Matches a catalogued alternative | 6 | 0 | 0 | 6 |
| B. TPC-DS date defect (SQL used `d_qoy`/`d_quarter_name` and the number matches a `d_qoy`-bucketed reference) | 14 | 18 | 5 | 37 |
| C. Right definition, answer rounded (e.g. 0.42 vs 0.4175) | 1 | 1 | 1 | 3 |
| D. Uncatalogued definition (read from the model's `definition_used`, labels listed in the script) | 10 | 0 | 0 | 10 |
| E. Unexplained | 1 (q33) | 0 | 0 | 1 |

Category B: `date_dim.d_qoy` and `d_quarter_name` are wrong on the first day of each quarter (450 rows; 2001-04-01 is labelled Q1). Questions about "Q3 2002"
that filter `d_year=2002 AND d_qoy=3` land one day off, which moved the answer by about 1% on q04 and q09 (beyond the 0.1% tolerance). The calendar-quarter ground truth is unchanged. The
quirk changes the expected value on 21 of the questions that drew a wrong answer (not computed for the rest). Category D (all C0): net_paid without netting returns (q05-q08), `customer.c_first_sales_date_sk` for new customers (q31),
"active" as any purchase in the calendar quarter (q40-q41), a 30-day "late" threshold (q43-q45).

## 4. Harness bugs found and fixed (before the grid)

1. Run folder named after question/condition was visible to the model as its working directory; now an opaque random name.
2. An outer-session variable filled every transcript with partial-message events; removed, transcripts gzip-compressed.
3. Drift-arm scoring attributed a stale-v1 answer to an unrelated alternative that happened to be within 0.1%; `stale_v1` is now checked first.
4. Leak-test positive control was mislabelled as a harness failure; relabelled.
5. Ground-truth hand SQL used `d_qoy` (same defect as category B); the hand-vs-compiler check caught it and it was fixed before any run.
No harness failures occurred during the 158 pilot runs. The dry run (11 sessions, `runs/dryrun/`) is excluded from every count here.

## 5. Usage and time

Total list-price cost of the 158 runs $8.96 (avg $0.057/run; the subscription is not billed per token). Tokens: input 930, output 117,374, cache-creation 1,820,727, cache-read 5,047,217.
Per run: avg 6.8 s wall (max 25.3 s), avg 3.0 turns, avg 0.96 `run_sql` calls (139 runs made exactly one query, 14 made none). Summed session time 1,081 s (2 workers ran in parallel, so elapsed time was shorter).
Subscription limit: the CLI's own `rate_limit_event` reported five-hour utilization 0 and seven-day utilization 0.03 in all 158 runs, i.e. no visible change at its reporting resolution
(account-wide, so it includes other use of the same login).

## 6. Proposed changes to the full-run design (NOT applied; for Sandeep to approve)

1. **Date defect.** The paper's question is metric-definition disagreement, but 37 of 57 wrong answers (23 of 25 in C1+C2) come from a generator defect. Options: (a) repair `d_qoy`/`d_quarter_name` in the
   database the model sees and in ground truth, and say so in the paper; (b) keep stock TPC-DS and note the defect in the DDL comments; (c) keep it as an unlabelled trap and report category B separately. I recommend (a).
2. **Answer precision.** Models rounded percent changes to 2 decimals, which cannot meet a 0.1% relative tolerance on a +0.4% change. Add "do not round" to the answer-format prompt, and score percent-change questions with an absolute tolerance.
3. **Catalog completeness.** Category D shows alternatives the catalog lacks (net_paid with no returns; period-length activity window; `c_first_sales_date_sk`; 30-day late threshold). Adding them now is circular
   (they come from model outputs). Suggest labelling them "observed in pilot", analysing them separately from the pre-registered alternatives, and extending the catalog from an independent enumeration before the full run.
   Related: metrics 1, 2, 5, 14, 16 list axes (e.g. A4 on metric 1) with no alternative that exercises them, which is why only 3 axes appeared.
4. **Questions.** Quarter-period questions are the ones most affected by 1; no question was changed after any run. If 1(a) is approved, re-run the pilot grid once before the full run (about $9 and under 20 minutes), since go criteria 3 and 4 were not met.
5. **Replication.** One run per cell gives no noise estimate; the full run should use at least 3 repetitions per cell.
6. **A5/A8 coverage.** No wrong answer was attributed to A5, A7, A8, A9 or A10; null-handling and grain differences did not surface at n=1. Worth checking after 1 and 3.

## 7. Versions, flags, model

Model `claude-sonnet-5-5`; Claude Code 2.1.346; Python 3.13.18; DuckDB 2.0.1 (TPC-DS SF1 via `dsdgen`, tpcds extension installed from a locally downloaded file, SHA-256 in `CHANGELOG.md`); mcp 1.30.0 (runner venv, `harness/runner-requirements.lock.txt`); PyYAML 6.0.4.
Exact command and isolation layers: `harness/ISOLATION_AND_LEAK_TEST.md` (`claude -p --model claude-sonnet-5-5 --output-format stream-json --verbose --no-session-persistence --tools "" --strict-mcp-config --mcp-config ... --allowedTools mcp__mp__run_sql,mcp__mp__submit_answer --permission-mode dontAsk --setting-sources "" --disable-slash-commands --max-turns 15 --append-system-prompt ...`, inside a private mount/PID namespace).
Deviation: no separate OS user (authentication does not carry over); see the isolation document. Every condition also carries Claude Code's built-in system prompt and four built-in host plugins. Caveats: n=1 per cell, one model, hand SQL and compiler written by the same author, `--max-turns` is not listed in `--help`.
