# MetricParity pilot — handoff for the planner

Working benchmark name: MetricParity. Pilot only; nothing here is a paper result. Every number traces to `reports/pilot_tables.json`, `reports/run3_breakdown.json` and the scripts in `scoring/` (repo `rsandy94/metricparity`, private).

## 1. The research idea
The same business metric (e.g. net revenue) gives different numbers on a BI dashboard and from an LLM agent, because each picks a different plausible definition. The paper measures how often and why they disagree, and whether a shared, tool-neutral semantic-layer contract makes them agree.

## 2. Binding rules (from the brief)
1. Public data only (TPC-DS generated locally). No employer or company data, code, schemas or definitions.
2. Never invent, estimate or round results. Every number comes from a logged run and a script in the repo; if something did not run, say so.
3. The builder (Claude) never answers benchmark questions; all answers come from fresh, isolated model runs.
4. Log every run: model, time, settings, condition, prompt/context hash, tokens, cost, duration, turns, transcript, answer.
5. Pin versions.
6. Stop after the pilot; do not start the full run; propose design changes in writing and apply none without Sandeep's approval.
7. Repo stays private.
8. Never change questions to push results toward the hypothesis; log every change.

## 3. Setup
One model (claude-sonnet-5-5), TPC-DS SF1 (DuckDB 2.0.1), 12 metrics, 11 ambiguity axes, 50 questions (45 answerable, 5 out-of-scope; 8 drift questions).
Conditions: C0 DDL only; C1 DDL + glossary; C2 DDL + contract; C2v2 drift arm (contract with two changed definitions). BI-own uses 4 deliberate alternative definitions; BI-contract is compiled from the contract.
Isolation: namespace sandbox run as root (documented deviation, not a separate OS user); leak test 6/6 passed (not re-run since).
Runs: run 1 (stock DB), run 2 (d_qoy/d_quarter_name repaired; same prompts), run 3 (do-not-round line, 3 repetitions, d_quarter_seq/d_fy_quarter_seq repaired). All archived in the repo.

## 4. Headline (run 3; 45 answerable questions × 3 reps = 135 per condition; 0 harness failures)
| | correct 0.1% | correct 5% | agrees BI-own | agrees BI-contract |
|---|---|---|---|---|
| C0 | 64 | 77 | 64 | 64 |
| C1 | 133 | 135 | 90 | 133 |
| C2 | 135 | 135 | 90 | 135 |
Earlier, 1 rep of 45: run 1 C0/C1/C2 = 12/26/39; run 2 = 17/41/43.
Drift: contract v2 24/24; stale glossary 3/24, all q45 (v1 and v2 answers differ by 0.055%, inside tolerance; so q45 cannot detect staleness). Excluding q45, stale 0/21.
Replicate stability: C0 20 cells all-correct, 23 all-wrong, 2 mixed (of 45); C1 44/0/1; C2 45/0/0.
Go criteria: 1, 2 (C0 vs BI-own 47.4%), 5, 6, 7 pass; 3 (wrong answers span only axes A3, A4, A6) and 4 (26 of 68 wrong answers match a catalogued alternative) FAIL.
Wrong answers: 68 (C0 66, C1 2, C2 0). 40 match no catalogued alternative (net_paid without returns 12, late >30 days 7, any-purchase-in-quarter activity 6, unit-based return rate 5, new customers via c_first_sales_date_sk 7, others 3). These family labels come from each answer's own stated definition and are NOT verified against the data in run 3.
Two C1 misses (q08, ~1.8% off) are undiagnosed.

## 5. Honest read: does it prove the hypothesis?
No. Directionally supportive and enough to justify a full run, but:
1. C1 (glossary) is nearly as good as C2 (contract), so the effect is "writing the definition down", not "a tool-neutral contract".
2. The contract contains working SQL; C2 may measure SQL reuse.
3. BI-contract is compiled from the same contract the agent reads, so agreement with it is close to built in. The real headline is agent vs BI-own (90/135 for C1 and C2, by design of BI-own).
4. One author wrote ground truth, questions, catalog and contract.
5. One model, synthetic data, 12 metrics, no confidence intervals.
6. Mechanism not shown: criteria 3 and 4 fail because the catalog misses most definitions the agent actually uses.
What would make it a real test: a definitions-without-SQL arm; independently written questions and alternatives; more models; confidence intervals; agent vs BI-own as headline.

## 6. Open decisions (none applied; need Sandeep's approval)
1. Replace or re-parameterise q45 so it can detect staleness.
2. Catalog: add observed definitions as a separate set, or enumerate independently (what criteria 3 and 4 need).
3. Diagnose the q08 C1 wrong answers.
4. Absolute tolerance for percent-change questions with tiny bases (q08, q45).
5. Scope of the full run (models, question count, BI setups): undefined.

## 7. Caveats
Cost: run 3 $16.11 list price for 474 sessions (avg $0.034); run 2 averaged $0.017; cause unverified. Subscription utilisation unchanged. Data quirks found in TPC-DS: d_qoy/d_quarter_name wrong on 450 first-of-quarter days (repaired in runs 2-3); d_quarter_seq offset (repaired in run 3); d_dow differs on 59 pre-1901 rows (untouched).
