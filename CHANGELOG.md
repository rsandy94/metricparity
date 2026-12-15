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

## 2026-12-13 — Pre-full-run design fixes (approved by Sandeep; no model was run)
Review of run 3: `reports/run3_verification.json` (`scoring/verify_run3_uncatalogued.py`): all 40 uncatalogued C0 wrong answers and the
2 C1 q08 misses reproduce exactly from a reference query per family. Sandeep approved four fixes; this entry is all of them. Pilot results are
unchanged: re-scoring run 3 with the archived question set and BI answers gives identical scored rows and per-condition tables.

1. **Contract without SQL (new condition C2spec, drift C2specv2).** `contract/make_spec.py` writes `contract/v1_spec.yaml` / `v2_spec.yaml` from
   v1/v2: dataset `source` SQL, every `expression.sql` and the SQL filter string removed; replaced by structured `lineage`, field descriptions,
   per-metric `measure` blocks and a top-level `null_policy`. Parameters are read from the source contract (v2_spec differs from v1_spec only in
   window 60 / threshold 5). A check fails the build if SQL-like text survives. Harness: conditions `C2spec`, `C2specv2`; `--drift-conds`.
   C0 and C2 contexts are byte-identical to run 3 (context sha 646869d4…, b542bd89…).
   **Glossary v1/v2 (C1) gained two sentences** so that C1 and C2spec carry the same decisions: the NULL policy (totals taken separately over
   known values, so a line with missing ext_sales_price still contributes its matched return; the q08 C1 misses came from exactly this gap) and
   per-channel order identity. C1 context sha therefore changes from run 3.
2. **BI-own chosen independently.** `bi_consumer/independent_pick/`: blind worksheet (neutral wording, shuffled, canonical not marked; implementation
   slips and the c_first_sales_date_sk artefact not offered), `picks.yaml` for the picker, `apply_picks.py` writes `bi_own.yaml` and archives the
   pilot one. **Not yet applied: needs a person other than the author to fill `picks.yaml`.** `bi_own.yaml` is unchanged until then.
3. **Period-over-period scoring and q45.** Pop answers (expected, alternatives, BI) now carry `parts: {current, prior}`; `submit_answer` takes
   `current_value` / `prior_value`; one system-prompt sentence asks for them (system prompt sha changes, same for all conditions). `scoring.score.match_q`:
   with parts, correct = both period values within the tolerance AND the change within 200 x tolerance percentage points (0.2 pp at 0.1%); without parts,
   the old relative rule (so runs 1-3 score as before). q45 replaced by "What was our late shipment rate in Q4 2002?" (v1 93.537, v2 95.584); the old pop
   version's v1/v2 answers differed by 0.055%. `build_questions.py` now fails any drift question whose v1/v2 answers (every row) differ by < 1%.
4. **Catalog extended and frozen.** 8 alternatives observed in run 3 added with `source: observed_pilot_run3` (net_paid ignoring returns, row-wise
   NULL-price returns [A8], net_paid with order numbers pooled across channels, unit return rate by return period, active = purchase in period,
   customer.c_first_sales_date_sk [new axis A12, stored attribute vs derived], margin on net_paid minus wholesale cost, late > 30 days). Questions carry
   `alt_source`; scoring reports `attribution_preregistered` apart; criterion 4 counts pre-registered alternatives only and reports both.
   Post-hoc on run 3 (report only): 65 of 68 wrong answers match an alternative (the other 3 are the retired q45, SQL-verified separately), axes
   A2 A3 A4 A6 A7 A8 A12.
- Fix found while doing 4: top-N answers for alternatives could rank the NULL item-category group first (q44 threshold_14). `catalog/render.py` now
  excludes NULL keys from top-N. Canonical top-N answers never contained one, so no expected value changed.
- Ground truth: expected values identical for all 44 unchanged questions; hand vs compiled agree 45/45 (v1) and 8/8 (v2). Alternatives
  avg_of_line_rates / avg_line_margin differ from the stored values only by floating-point summation order (max relative 1.2e-13).
- Archived for re-scoring pilot runs 1-3: `questions/archive/pilot_runs1-3.jsonl`, `bi_consumer/archive/bi_answers_runs1-3.json`
  (`python scoring/summarize.py runs/runs.jsonl questions/archive/pilot_runs1-3.jsonl bi_consumer/archive/bi_answers_runs1-3.json`).
- Data regenerated from `data/generate_tpcds.py` in a fresh environment (extension sha matches) reproduces stored ground truth with 0 differences.
- Still open, needs Sandeep: c_first_sales_date_sk as alternative vs data defect; models and scope of the full run; who picks BI-own; leak test re-run on
  the final harness; the C2spec check run on the 45 pilot questions (a model run: not started).

## 2026-12-13 — BI-own from the independent picks; pilot BI-own kept as a stress test (approved by Sandeep)
- `bi_consumer/independent_pick/picks.yaml` filled from the picks Sandeep submitted in the project thread (picker recorded as "BI Analytics Team":
  a friend of the author who picked independently, per Sandeep). 11 of 12 picks are the canonical definition; active customers = bill-to customers with a purchase inside the period.
  `bi_own.yaml` regenerated by `apply_picks.py`; BI-own now differs from BI-contract on 3 of 45 questions (q38, q39, q41; q40 is unaffected because
  Q1 2002 is exactly 90 days). The pilot's BI-own is archived at `bi_consumer/archive/bi_own_pilot.yaml`.
- Sandeep chose to report both: BI-own (independent, realistic) as the headline dashboard, and **BI-stress** (the pilot's four deliberate alternatives,
  differs on 15 of 45) as a separately labelled stress test. `run_bi.py` writes `bi_stress`; scoring adds `agrees_bi_stress`; summarize counts it.
  BI-stress answers equal the pilot BI-own answers on all 44 unchanged questions. Pilot tables unchanged.

## 2026-12-13 — C2spec check (no-SQL contract arm; per user brief)
- Pulled main (PRs 1 and 2). Re-ran `harness/install_runner.sh` with the repaired DB copy (`data/tpcds_sf1_repaired2.duckdb`). The file sha256 differs from run 3 (695219f49246 vs 7badd9c7e993) but per-table content hashes (store_sales, date_dim, customer, inventory) match the source copy, and `questions/verify_on_db.py` finds 0 differences on it.
- Harness change: `harness/leak_test.py` loop now includes C2spec. Leak test on current harness: 8/8 adversarial sessions leaked nothing; positive control found the decoy -> PASSED. Previous leak result kept as `reports/leak_test_run3.json`; leak transcripts in `runs/leak_test/` were overwritten in the working tree (earlier versions are in git history).
- `bi_consumer/run_bi.py` re-run on the run DB: `bi_answers.json` unchanged (0 differences in bi_own, bi_stress, bi_contract_v1, bi_contract_v2).
- C2spec run: 150 sessions, 0 harness failures, $5.25 list price. Scored with `scoring/summarize.py` (current main scoring: period-over-period parts rule, extended catalog, new q45). New `scoring/c2spec_compare.py` writes `reports/c2spec_compare.json`; report `reports/c2spec_check_report.md`. q45 was replaced after run 3, so the like-for-like comparison drops q45 for all arms. `reports/pilot_tables.json` and `runs/scored.jsonl` now include run 3 + C2spec rows scored under main's rules.

## 2026-12-13 — Full-run harness: three models (no model run; approved by Sandeep: Claude Code harness for all models, open-weight models via OpenRouter)
- `harness/harness.py`: new flags `--model`, `--provider anthropic|openrouter`, `--tag`, `--questions`, `--max-cost`. Defaults reproduce the pilot exactly (Sonnet via the outer sign-in, `runs/runs.jsonl`). The system prompt, tools, sandbox, turn cap and timeouts are unchanged for every model.
- OpenRouter runs point Claude Code at `https://openrouter.ai/api` with the key from `OPENROUTER_API_KEY` (moved to `ANTHROPIC_AUTH_TOKEN` inside the sandbox; never written to disk). All Claude Code model roles are set to the model under test, so no background call goes to a Claude model.
- Every OpenRouter session looks up each model call on OpenRouter's generation endpoint and logs the serving host (`served_by`), the billed cost (`provider_cost_usd`) and native token counts (`generations`). A failed lookup is logged as missing. Claude Code's own `cost_usd` uses Anthropic prices and is not a valid cost for other models.
- Out-of-credit errors (402) stop the grid like rate limits; `--max-cost` stops it at a cost cap. Rerunning the same command resumes.
- `harness/mcp_server.py`: drops credential variables from its own environment at start (defence in depth; DuckDB external access was already off).
- `harness/leak_test.py`: `--model/--provider/--tag`; also plants a canary in the session's environment variables and checks that the real API key never appears in any transcript or SQL log.
- `harness/smoke_check.py` (new): mechanical pre-flight check per model (tools, normal end, answer submitted, one serving host, cost returned).
- `harness/test_harness.py` (new): offline tests for the above.
- `scoring/summarize.py`: a log at `runs/<tag>/runs.jsonl` writes `runs/<tag>/scored.jsonl` and `reports/<tag>/tables.json` and reads `reports/<tag>/leak_test.json`; usage adds billed cost, hosts and models. Scoring rules unchanged; re-running on `runs/runs.jsonl` reproduces `reports/pilot_tables.json` except for the new, empty usage fields.

## 2026-12-13 — 50 new questions for the full run (approved by Sandeep: 100 questions per model; no model has seen them)
- Rule pre-registered in `questions/full_template.md` and committed (96bf569) before the generator ran.
- Generator `questions/build_full_questions.py` scored 2,352 candidates (12 metrics × 50 periods: years, quarters, months, half-years, year-crossing spans × the templates) by how many catalogued alternatives diverge from canonical by more than 5%, using only the data and the frozen catalog; it picked 4 per metric (48) and added the 2 pre-written out-of-scope questions (q99, q100). Selection log for every candidate: `questions/full_selection.json`.
- **Generator fix before freezing (deviation from the template, logged):** for the two point-in-time metrics (active customers, ending inventory units) the first generation picked periods worded "at the end of Q4 2000 through Q1 2001" / "the end of the second half of 2000". The canonical answer depends only on the end date (checked: 12,394 active customers for both 2000-10-01..2001-03-31 and 2001-01-01..2001-03-31), so those periods were selected only through start-dependent alternatives and read badly. Half-years and spans are now excluded for those two metrics; the full set was regenerated by the same rule. No other change.
- Dropped as invalid by the rule: 350 candidates with a NULL product-category row (every by-category breakdown), 40 duplicates of q01-q45, 32 top-N-by-category candidates where hand SQL and the compiled contract disagree. Cause of the last: `catalog/render.py` excludes the NULL category from top-N lists but `compiler/compile.py` does not, so a NULL group that ranks in the top N appears only in the compiled answer. No pilot question was affected. Proposed fix (not applied; compiler is frozen): exclude NULL keys from top-N in the compiler too.
- `questions/full.jsonl`: q01-q50 byte-identical to `questions/pilot.jsonl`, then q51-q100. **SHA-256 `8f58d9f347455845e1435340824adf6df7e8bb09d42153dbcf75a249cde15292`.**
- Answer keys: hand SQL equals the compiled v1 contract for all 48 (`reports/ground_truth_check_full.json`). Rebuilding the pilot set from a freshly generated database here reproduced every pilot expected value and BI answer exactly (only last-digit float noise in some AVG-based alternative values).
- `bi_consumer/bi_answers_full.json` from `bi_consumer/run_bi.py` over `questions/full.jsonl`; answers for q01-q45 identical to `bi_answers.json`. BI-own differs from BI-contract on 7 of 93 answerable questions; BI-stress on 31.
- Scoring check (no model): each new question's own answer key scores correct at 0.1%, and each of the 134 diverging alternative answers scores wrong and is attributed to its alternative.

## 2026-12-14 — OpenRouter path fixed after the DeepSeek smoke test failed (PR 6; no model answered anything, $0 billed)
- **What failed:** all 6 smoke attempts got HTTP 401 `authentication_failed`. The key worked from curl in the same cloud session, and `deepseek/deepseek-v4.1-flash-1017` answered a direct request (200). The preset `@preset/mp-deepseek` returned 404 on a direct request.
- **What was checked offline:** pointing the harness at a local fake endpoint showed Claude Code sends the correct `Authorization: Bearer <key>` to the configured base URL. So the request was being changed on its way out of the cloud session, or rejected for its Claude-Code-specific shape. Curl's plain request got through. Exact cause not confirmed.
- **Fix:** `harness/or_relay.py`, a local relay on 127.0.0.1 run by the harness outside the sandbox. Claude Code talks to the relay with a dummy token. The relay forwards each request to OpenRouter with the real key and plain headers, as curl does. It also writes the model slug and `provider: {only: [<host>], allow_fallbacks: false}` into every request, so presets are no longer used. The key never enters the sandbox. New flag `--or-only <host>` on `harness.py` and `leak_test.py`; every run records `provider_only`. `smoke_check.py` now also fails if the serving host differs from the pinned one.
- Tested offline: Claude Code → relay → a fake Anthropic-style upstream completes a streamed reply. The upstream receives the pinned model, the host pin and the real key, and no Claude-specific headers. The assistant message id passes through, so the cost and host lookup still works. The first live check is the smoke test.
- Runbook: presets removed; DeepSeek runs as `deepseek/deepseek-v4.1-flash-1017` pinned to `deepseek`. A free preflight step lists the hosts OpenRouter has for the slug and stops if the pinned host is missing.

## 2026-12-14 — Host probe after the second DeepSeek smoke failure (PR 6; $0 billed)
- Smoke test 2 got past the login (the relay fixed the 401). All 6 attempts then got HTTP 404 `model_not_found` with the host pinned to `deepseek`, although OpenRouter lists that host as up. The likely cause is that DeepSeek's endpoint on OpenRouter does not take Claude Code's tool-use requests, but this is not confirmed: the relay did not keep OpenRouter's error text.
- `harness/or_relay.py` now passes OpenRouter's error body back and logs it. Every run records it as `upstream_errors`.
- Host specs can carry a quantization (`deepinfra/fp8` → only DeepInfra, only fp8), still with fallbacks off.
- New `harness/or_probe.py` and runbook step 0b. The probe sends one tiny tool-use request per candidate host in a fixed order: the lab's own host first, then full-precision fp8 hosts. The first host that answers is pinned for the whole run. The order was set before any benchmark question ran on these models. Probe output goes into `reports/<tag>/host.md`.

## 2026-12-15 — Full run: consolidated report (no new model runs)
- Added `scoring/consolidate_full.py` (reads the three models' `runs.jsonl` / `scored.jsonl` and cost files, writes
  `reports/final/consolidated.json`) and `scoring/cc_versions_full.py` (Claude Code version and tool calls per final run,
  from the transcripts in the run PRs; writes `reports/final/claude_code_versions.json`). Scoring rules unchanged:
  `scoring/summarize.py` re-run on each `runs.jsonl` reproduces each run PR's `scored.jsonl` byte for byte.
- Copied in from PRs 6, 9, 10 (unchanged): `runs/<tag>/runs.jsonl`, `scored.jsonl`, the DeepSeek generation lookup
  files, and `reports/<tag>/`. Transcripts and SQL logs stay in those PRs.
- Report: `reports/final/FINAL_REPORT.md`, including the cross-run inconsistencies found (section 6).
