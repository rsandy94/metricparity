# Changelog

All design changes, fixes and drops are logged here (brief section 3, 4.3, 8).

## 2026-12-13 — Setup
- Python 3.13.18; DuckDB 2.0.1 (pinned in `requirements.lock.txt`).
- **tpcds extension install deviation (approved by Sandeep):** `INSTALL tpcds` fails through the
  environment proxy. The extension was instead downloaded with curl from
  `https://extensions.duckdb.org/v2.0.1/linux_amd64/tpcds.duckdb_extension.gz`, gunzipped, and
  installed from the local file (`INSTALL '<path>'`). SHA-256 of the unzipped file:
  `dfbad88e0d557e03e97014b0cd8284da6d1870e9b51ef3d8b597a81b3d4a8d6c`.
- TPC-DS SF1 generated with `CALL dsdgen(sf=1)` via `data/generate_tpcds.py`. No seed parameter is
  exposed by DuckDB's dsdgen; output is deterministic for a given DuckDB version and sf. Row counts
  match the standard SF1 sizes (e.g. store_sales 2,880,404; catalog_sales 1,441,548; web_sales 719,384).
- Raw data (`data/*.duckdb`) is git-ignored; only generation scripts are committed.

## 2026-12-13 — Contract, compiler, catalog, questions (pre-run; no model has been run)

### Spec alignment
- OSI has been renamed **Apache Ossie** (`open-semantic-interchange/OSI`, core spec draft 0.3.0.dev0, not "v0.1").
  Contract field names follow it (`datasets[name, source, primary_key, fields[expression.sql, dimension.is_time, datatype]]`,
  `metrics[name, expression.sql, description]`). Ossie's portable SQL has no as-of window, cohort or snapshot
  semantics, so metrics 9, 10, 11, 17 carry `kind` + parameters in a `metricparity` `nonportable_extensions` block;
  the compiler reads that block. Dataset `source` is a SQL query (allowed by the spec) that unions the three channels.

### Schema differences found against the brief
- DuckDB's TPC-DS tables have **no column comments**; C0 needs them, so `data/make_ddl.py` writes neutral
  physical descriptions (no metric guidance). Only 12 of 24 tables are described in the DDL
  (3 sales, 3 returns, inventory, date_dim, item, customer, customer_address, warehouse). The per-run DB copy
  must contain the same 12 tables (to do in harness).
- Catalog returns amount column is `cr_return_amount` (store/web: `*_return_amt`).
- Store sales have a single customer (`ss_customer_sk`) and no ship date: for store lines bill-to = ship-to and
  ship date is NULL. A5 therefore only differs for catalog/web; late shipment rate covers catalog + web only.
- Sales: (ticket/order, item) is unique in all three sales and three returns tables and no return is orphaned,
  so "matched return" has no fan-out; any double counting would come from an answerer's own joins.

### Data quirks (affect ground truth and the model under test)
- **`date_dim.d_qoy` / `d_quarter_name` are wrong on the first day of each quarter** (450 rows; e.g. 2001-04-01 has
  d_qoy=1, '2001Q1'). Ground truth uses calendar quarters from `d_date`. An answerer who filters `d_year`+`d_qoy`
  will be off by one day per quarter boundary. My first hand SQL used `d_qoy`; the hand-vs-compiler check caught it
  (q11, q15 disagreed) and the hand SQL was fixed. Left as a natural trap; flagged for Sandeep (see report proposals).
- About 4.5% of store rows have NULL customer, sold date, quantity and list/discount amounts; ~4.5% of catalog and
  web sold/ship/customer keys are NULL (A8). Rows with a NULL sold date cannot be placed in a period and are excluded.
- Store `ext_discount_amt` is not list minus sales price (it tracks the coupon amount); catalog/web are exactly list minus sales.
- Gross margin is negative overall (-16% in 2002): synthetic wholesale cost often exceeds sales price.
- Ship lag is synthetic (catalog 2-90 days, web 1-120 days), so ~93% of lines are "late" at 7 days.
- `price_x_qty` alternative for metric 1 is NOT identical to canonical (earlier I believed it was; the check ignored NULLs):
  it differs where quantity or unit price is NULL but ext_sales_price is present.
- `inventory`: weekly snapshots; 5% NULL quantity_on_hand; warehouse 5 has NULL name, so the warehouse dimension is the key.

### Definition choices where the brief was open (fixed before any run)
- Active customers: window is `(end - N days, end]`; as-of date is the period end; NULL customers excluded.
- New customers: first purchase over all history, bill-to customer, NULL customers excluded. Alternatives:
  first purchase within some channel in period; first store purchase in period.
- Repeat rate: customers with >=1 order in period (NULL customer excluded); alternatives: 2+ lines; 2+ orders within one channel.
- Return rate canonical: matched returns of period sales / gross of period sales, percent. Count-based alt: returned lines / lines.
- Late shipment: lines with both dates known, catalog + web, sold in period; order-level alt: share of orders with any line late.
- Gross margin `net_profit basis` = net_profit / net_paid. Discount `include_coupons` = (SUM ext_discount_amt + SUM coupon_amt) / SUM ext_list_price.
- Percent metrics are in percent units; "period-over-period" answers are the relative percent change (current/prior - 1) * 100.
- Metric 1 lists axis A4 but no A4 alternative, and metrics 2, 5, 14, 16 similarly list axes with no matching alternative;
  tags follow the alternatives actually listed. Not changed; candidate design change.

### Questions
- 50 questions: 45 answerable (8 drift on metrics 9 and 19), 5 out of scope. File has one extra field `query`
  (structured spec used by the BI consumer and scorer; never shown to the model).
- Out-of-scope: the brief's example "customer age" is answerable (`c_birth_year` exists), so it was not used.
  Used: marketing spend/ROI, NPS by store, competitor prices, web conversion rate, supplier lead times.
- Drift convention: `expected` is the v1 answer (main grid, all conditions); `drift.v2_expected` is the answer under contract v2.
  The C1 (v1 glossary) runs on the 8 drift questions double as the "stale" arm; the 8 extra runs are C2 with contract v2.
- **Questions changed before any run (ground-truth ill-posed, not result-driven):** q19 (return rate, top-3 categories 2001)
  and q27 (discount rate, top-3 categories 2001) had the NULL-category group ranked first, which has no name an answerer
  could give. Replaced with a by-quarter breakdown (q19) and a top-2-quarters question (q27).
- No question dropped. Hand SQL vs compiled SQL agree to 6 significant figures (rel 1e-6) on 45/45 answerable
  questions, and on the 8 drift questions under v2 (`reports/ground_truth_check.json`).
- Caveat: "hand SQL" is the catalog canonical SQL, written on raw tables with per-channel macros, by the same author
  as the compiler. The check finds implementation bugs (it found the d_qoy one) but not shared conceptual errors.

## 2026-12-13 — BI consumer, scoring, harness (pre-run; the pilot grid has NOT been run)
- BI consumer: `bi_consumer/bi_own.yaml` fixes the four BI-own alternatives (net revenue by return date, return rate by return
  period, active customers 365-day, ending inventory average over snapshots) before any run. `bi_consumer/run_bi.py` writes
  `bi_answers.json` for BI-own, BI-contract v1 and v2 (drift questions). BI-own differs from BI-contract on 15 of 45 questions.
  BI-own is not changed by the v2 drift (the separate team's dashboard is not updated).
- Scoring (`scoring/`): deterministic, tolerance 0.1% (also 1%, 5%), key normalisation (quarters, case, numeric labels),
  attribution to every catalogued alternative within 0.1% (else "other"), `stale_v1` attribution in the drift arm, unit x100 diagnostic.
  Unit-tested (`scoring/test_score.py`).
- Harness (`harness/`): see `harness/ISOLATION_AND_LEAK_TEST.md`. Resumable append-only `runs/runs.jsonl`; one retry only for harness failures
  (timeout, API error, failed init check, no result event); turn-cap hits and no-submission are model outcomes; a rate limit stops the run cleanly.
  Per-run record: model, UTC start, flags, prompt/context/system-prompt hashes, tokens, list-price cost, turns, wall time, SQL calls,
  answer, rate-limit utilization (five_hour / seven_day, from the CLI's own events), gzip raw stream-json transcript, SQL log.
- **Deviation:** no separate OS user (authentication does not carry over; see isolation doc). Mount/PID namespace + tool restriction instead.
- Pinned: Claude Code 2.1.346, DuckDB 2.0.1 (runner venv: `harness/runner-requirements.lock.txt`, mcp 1.30.0; mcp 2.x renamed the server API so it is pinned `<2`).
- Harness bugs found and fixed while building: (1) run folder named after question/condition was visible to the model as its cwd -> opaque names;
  (2) outer-session variable made every transcript full of partial-message events -> removed; (3) scoring attributed a stale-v1 answer in the drift arm to an
  unrelated alternative that happened to be within 0.1% -> `stale_v1` checked first; (4) leak-test positive control was mislabelled a harness failure.
- Leak test: PASSED (6/6 adversarial sessions leaked nothing; positive control found the visible decoy). See `reports/leak_test.json`.
- Dry run (excluded from the pilot; `runs/dryrun/`): 11 sessions on q01, q05, q38, q46 across conditions to test the pipeline.
  Not used for any result. Avg list-price cost ~$0.054/run, ~6 s/run, ~3 turns.
- Observed during the dry run (not pilot data): a C0 answer to q38 defined "active" as any purchase in the calendar quarter and filtered on
  `d_qoy=3`; that is neither the canonical nor a catalogued alternative and is attributed "other". To be examined in the pilot attribution.

## 2026-12-13 — Pilot grid run and report (nothing in the design changed after the runs)
- Ran the full grid: 150 main runs (50 questions x C0/C1/C2) + 8 drift runs (C2 with contract v2) = 158 sessions, 0 harness failures.
  Raw logs: `runs/runs.jsonl`, `runs/transcripts/`, `runs/sql_logs/`; scored: `runs/scored.jsonl`; tables: `reports/pilot_tables.json`.
- Go criteria 3 (axes in attribution) and 4 (wrong answers matching a catalogued alternative) FAIL as scored. Post-hoc diagnostics
  (`scoring/posthoc_qoy.py`, `scoring/breakdown.py`, outputs in `reports/`) explain the 57 wrong answers: 6 catalogued alternative,
  37 TPC-DS `d_qoy` date defect, 3 rounding only, 10 uncatalogued definitions, 1 unexplained. Diagnostics do not change any score.
- No question, definition, catalog entry or ground-truth value was changed after seeing results. Design changes are proposed in `reports/pilot_report.md` section 6, awaiting approval.
- Correction of a statement made during the diagnostics: an early count of "45 wrong answers explained by d_qoy" was too generous; the verified figure is 37 (SQL used d_qoy AND the number matches a d_qoy-bucketed reference).

## 2026-12-13 — Run 2 setup: date-column repair (approved by Sandeep)
- Approved design change: repair `date_dim.d_qoy` and `d_quarter_name` (wrong on 450 first-of-quarter days). `data/repair_date_dim.py`
  writes a repaired COPY (`data/tpcds_sf1_repaired.duckdb`, git-ignored); the stock DB is kept. Only those two columns change.
- Ground truth is unchanged: `questions/verify_on_db.py` recomputes expected, all 28 alternatives and the v2 drift values on the repaired
  DB and finds 0 differences (answers are derived from `d_date`, not from the faulty columns).
- NOT repaired, flagged: `d_quarter_seq` / `d_fy_quarter_seq` step on Mar 1, Jun 1, Sep 1, Dec 1 (one-month offset convention, a different oddity);
  `d_dow` differs from DuckDB's weekday numbering on 59 pre-1901 rows. Not part of the approved change.
- Pilot run 1 archived unchanged in `runs/pilot1/` and `reports/pilot1/` (stock DB). Run 2 is the same 158-session grid, same prompts/flags/model;
  the date repair is the only change. Each run record now also stores `run_db_sha256`.

## 2026-12-13 — Run 2 results (repaired date columns; 158 sessions, 0 harness failures)
- Correct at 0.1% (C0/C1/C2, of 45): run 1 = 12/26/39; run 2 = 17/41/43. At 5%: C0 24, C1 45, C2 45. Out-of-scope refusals 5/5 per condition; 1 false refusal (q42 C0).
- Drift arm: stale (C1 on drift questions) 0/8 correct; contract v2 8/8.
- Go criteria 1, 2, 5, 6, 7 pass; 3 (axes A3, A4, A6 only) and 4 (8 of 33 wrong answers match a catalogued alternative) still FAIL.
- Verified breakdown of the 33 wrong answers (`reports/manual_labels.json`, `scoring/breakdown.py`; numbers checked by SQL): 8 catalogued alternative,
  1 catalogued alternative after rounding, 10 rounding only on the correct definition, 14 uncatalogued definitions (all C0), 0 date defect.
  Labels are keyed to run 2 run_ids; the earlier MANUAL dict in breakdown.py was run-1 specific and was replaced. The mechanical script disagrees with the final labels on 17 answers (printed by the script).
- Run-to-run noise (`scoring/run_noise.py`): on the non-quarter questions, 50 of 54 answers were identical between runs and 2 of 51 correctness flags flipped (q29 C0, q24 C1). Runs are single samples, so small differences are within noise.
- Cost: run 2 list-price total $2.694 vs $8.96 in run 1. Cause not verified (possibly prompt-cache state).
- Nothing else changed. Questions, catalog, contract and ground truth untouched. Proposals remain unapproved.

## 2026-12-13 — Run 3 (approved by Sandeep: do-not-round prompt line, 3 repetitions, quarter-seq repair)
- Changes vs run 2, and only these: (a) one added answer-format line "Do not round. Submit numbers exactly as your query returns them, at full precision." (system prompt sha changed);
  (b) 3 repetitions per cell (run ids `__r1..r3`; 474 sessions); (c) `d_quarter_seq` and `d_fy_quarter_seq` recomputed as (year-1900)*4+quarter via `data/repair_date_dim.py --quarter-seq`
  (24,400 rows changed; d_qoy/d_quarter_name repair kept). Ground truth re-verified on the new DB copy: 0 differences. Run DB sha256 starts 7badd9c7e993.
- Run 2 archived in `runs/pilot2/`, `reports/pilot2/`. Harness got `--reps`. Scoring tolerances, questions, catalog, contract unchanged. Catalog extension was NOT approved and NOT done.
- Results: `reports/pilot_report.md` (run 3). 474 sessions, 0 harness failures, list-price cost $16.11.
- `scoring/breakdown_run3.py` is new; its labels for uncatalogued answers come from reading each answer's own definition_used and are not SQL-verified in run 3.
