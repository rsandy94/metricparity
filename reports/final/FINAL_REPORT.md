# MetricParity full run: consolidated results (Sonnet 5.5, DeepSeek V4.1 Flash, Qwen 3.8 Flash)

Every number below comes from `reports/final/consolidated.json`, written by `python -I scoring/consolidate_full.py`,
or from `reports/final/claude_code_versions.json` (`scoring/cc_versions_full.py`, which reads the transcripts),
from the logged runs of PR 6 (DeepSeek), PR 9 (Qwen) and PR 10 (Sonnet). The per-model scoring
(`scoring/summarize.py`) was not changed; I re-ran it on each model's `runs.jsonl` and it reproduced each PR's
`scored.jsonl` byte for byte. Percentages are of runs unless a line says "questions". Intervals are 95% Wilson
intervals that treat runs as independent; the paired tests in section 3 use questions as the unit instead.

## 1. What ran, and is it complete

| | Sonnet 5.5 | DeepSeek V4.1 Flash | Qwen 3.8 Flash |
|---|---|---|---|
| Model ID | `claude-sonnet-5-5` | `deepseek/deepseek-v4.1-flash-1017` | `qwen/qwen3.8-flash` |
| Provider, host | Anthropic (Claude plan) | OpenRouter, DeepInfra fp8 only | OpenRouter, Alibaba only |
| Final runs / expected | 1,248 / 1,248 | 1,248 / 1,248 | 1,248 / 1,248 |
| Missing, duplicate runs | 0, 0 | 0, 0 | 0, 0 |
| Attempts logged | 2,316 | 1,248 | 1,250 |
| Harness failures (final runs) | 0 | 0 | 0 |
| Harness-failure attempts | 1,068, all usage-limit refusals | 0 | 0 |
| Turn-cap hits (final runs) | 0 | 17 | 1 |
| Leak test | passed | passed | passed |

Grid per model: 100 questions (93 answerable, 7 out of scope) x C0, C1, C2spec, C2 x 3 reps = 1,200, plus 8 drift
questions x C2v2, C2specv2 x 3 reps = 48.

**Identical across all three models** (checked on every final run): questions file SHA-256, system prompt SHA-256,
context SHA-256 for each of the 6 conditions, the Claude Code CLI flags apart from the model name, the 15-turn cap,
and the two tools the model saw (`run_sql`, `submit_answer`). Claude Code was 2.1.346 for every run except 459 Sonnet
runs, which ran on 2.1.347 (see section 6, item 11).

## 2. Main results

### 2.1 Correct answers (canonical definition, 0.1% tolerance), answerable questions, 279 runs per cell

| Condition | Sonnet 5.5 | DeepSeek V4.1 Flash | Qwen 3.8 Flash | All three (837 runs) |
|---|---|---|---|---|
| C0 schema only | 128 (45.9%, 40.1-51.7) | 107 (38.4%, 32.8-44.2) | 130 (46.6%, 40.8-52.5) | 365 (43.6%, 40.3-47.0) |
| C1 prose glossary | 279 (100%, 98.6-100) | 276 (98.9%, 96.9-99.6) | 270 (96.8%, 94.0-98.3) | 825 (98.6%, 97.5-99.2) |
| C2spec contract, no SQL | 279 (100%, 98.6-100) | 274 (98.2%, 95.9-99.2) | 273 (97.8%, 95.4-99.0) | 826 (98.7%, 97.7-99.3) |
| C2 contract with SQL | 279 (100%, 98.6-100) | 279 (100%, 98.6-100) | 278 (99.6%, 98.0-99.9) | 836 (99.9%, 99.3-100) |

At 1% and 5% tolerance C0 rises only a little (Sonnet 131 / 144, DeepSeek 110 / 127, Qwen 133 / 154), so C0 errors
are different definitions, not rounding.

Questions answered correctly in at least 2 of 3 reps (of 93): C0 42 / 38 / 42 (Sonnet / DeepSeek / Qwen);
C1 93 / 93 / 92; C2spec 93 / 91 / 92; C2 93 / 93 / 93.

### 2.2 Agreement between the agent and a dashboard (0.1% tolerance)

| Condition | vs BI-own (independent dashboard) | vs BI-contract (dashboard compiled from the contract) |
|---|---|---|
| C0 | Sonnet 51.3%, DeepSeek 43.0%, Qwen 51.6%; all 407/837 (48.6%, 45.3-52.0) | 365/837 (43.6%) |
| C1 | 763/837 (91.2%) | 825/837 (98.6%) |
| C2spec | 764/837 (91.3%) | 826/837 (98.7%) |
| C2 | 773/837 (92.4%) | 836/837 (99.9%) |

BI-own matches the canonical answer on 86 of 93 questions by design, so an agent that is always canonical can agree
with it on at most 92.5% of runs. The headline contrast is the status quo against the shared contract: an agent with
only the schema agrees with an independently built dashboard on 48.6% of answers. When both sides use the same
contract, agreement is 99.9%.

### 2.3 Drift test (metric 9 to 60 days, metric 19 to more than 5 days; 24 runs per cell)

| Arm | Sonnet | DeepSeek | Qwen |
|---|---|---|---|
| Stale v1 glossary, scored against v2 | 0 correct; 24 give the v1 answer | 0; 24 | 0; 24 |
| C2v2 contract | 24 correct | 23 | 23 |
| C2specv2 contract without SQL | 24 | 23 | 24 |

All 72 stale-glossary runs returned the old definition's value, and 141 of 144 contract runs returned the new one.

## 3. Paired comparisons between conditions (question level)

Each unit is one question for one model. It compares the number of correct reps (0-3) under two conditions. The
test is an exact two-sided sign test, with ties dropped.

| Comparison | Sonnet better/worse | DeepSeek | Qwen | Pooled (279 units) | Pooled p |
|---|---|---|---|---|---|
| C0 to C1 | 53/0 | 68/1 | 64/3 | 185/4 | 1.34e-49 |
| C0 to C2spec | 53/0 | 66/0 | 67/2 | 186/2 | 9.06e-53 |
| C0 to C2 | 53/0 | 68/0 | 67/0 | 188/0 | 5.1e-57 |
| C1 to C2 | 0/0 | 3/0 | 8/1 | 11/1 | 0.00635 |
| C2spec to C2 | 0/0 | 2/0 | 5/1 | 7/1 | 0.0703 |
| C1 to C2spec | 0/0 | 1/2 | 7/5 | 8/7 | 1.0 |

Any written definition (prose, contract, or contract with SQL) removes almost all of the C0 gap for every model.
The SQL in the contract adds a small further gain for the two smaller models (pooled C1 to C2: 11 better, 1 worse).
Most of their remaining C1 and C2spec errors are about answer format or sign, not the definition (section 4.2). The
prose glossary and the SQL-free contract do the same (8 better, 7 worse). For Sonnet, C1, C2spec and C2 are all at
100%, so this design cannot separate them for Sonnet (a ceiling effect).

## 4. Why answers differ

### 4.1 Wrong answers by ambiguity axis (main grid, all conditions)

| | Sonnet | DeepSeek | Qwen | Pooled |
|---|---|---|---|---|
| Wrong answers | 146 (all C0) | 167 (C0 159, C1 3, C2spec 5) | 165 (C0 149, C1 9, C2spec 6, C2 1) | 478 |
| Match a pre-registered alternative | 62 | 59 | 49 | 170 (35.6%) |
| Match an alternative first observed in the pilot | 78 | 71 | 45 | 194 |
| Match no catalogued alternative ("other") | 6 | 37 | 71 | 114 (23.8%) |

Axis counts (a wrong answer can carry more than one axis): A3 amount column 174, A4 time anchor 99, A2 returns
netting 64, A6 activity window 56, A12 stored attribute vs derived 50, A7 grain 13, A10 snapshot vs flow 2,
A1 channel scope 1. A5, A8, A9 and A11 never occur.

The most frequent alternatives are the same for all three models: net revenue that ignores returns (64), return rate
by return period (51), new customers from the stored `c_first_sales_date_sk` (50), average order value on net_paid
(44), and active customers as "purchased in the period" (42).

C0 accuracy by metric (correct runs out of 24, or 21 for metrics 10, 16, 17; Sonnet / DeepSeek / Qwen). Net revenue
0 / 0 / 0, return rate 0 / 0 / 1, late shipment rate 0 / 0 / 10, active customers 3 / 0 / 3, new customers
2 / 3 / 8 (of 21), average order value 0 / 2 / 10, gross margin % 7 / 1 / 6 (of 21). Gross revenue 24 / 24 / 22,
ending inventory 21 / 20 / 21 (of 21), discount rate 24 / 16 / 24, orders 23 / 20 / 15, repeat purchase rate
24 / 21 / 10.

**Models agree with each other on the wrong definition.** In C0, all three models have the same majority outcome
on 53 of 93 questions. On 22 of those 53 the shared outcome is the same wrong alternative. So the C0 errors are
systematic defaults, not noise.

### 4.2 Answer-format near misses (diagnostic; scoring unchanged)

Some wrong answers contain the expected numbers but in a different shape or sign:

- **DeepSeek, 7 of its 8 C1 and C2spec errors:** a percent change on a negative base (gross margin) is given with
  the opposite sign, although both period values are right (q34, q86).
- **Qwen, 9 of its 16 C1, C2spec and C2 errors:** two shapes. Some answers give the right single value plus a
  breakdown; the scorer reads the rows, so these count as wrong. Others answer a top-N with extra rows.
- **Qwen C0:** 5 more answers: 4 with these shapes and 1 sign flip.
- **Sonnet:** none.

The lists of runs are in `consolidated.json` under `format_near_misses`.

### 4.3 Run-to-run consistency (questions where all 3 reps give the same outcome, of 100)

| | C0 | C1 | C2spec | C2 |
|---|---|---|---|---|
| Sonnet | 85 | 99 | 100 | 99 |
| DeepSeek | 54 | 97 | 99 | 99 |
| Qwen | 49 | 92 | 95 | 99 |

Without definitions, the two smaller models pick a different definition from one rep to the next on about half the
questions. With any written definition they become almost fully consistent.

### 4.4 Pilot questions and new questions

C0 accuracy on the original pilot questions (q01-q50) and the 50 new ones generated by the pre-registered rule
(q51-q100):

- **Sonnet:** 45.9% on the pilot questions and 45.8% on the new ones.
- **DeepSeek:** 40.0% and 36.8%.
- **Qwen:** 46.7% and 46.5%.

C2 is 99.3-100% on both sets. The pilot questions did not inflate the gap.

## 5. Usage and cost

| | Sonnet 5.5 | DeepSeek V4.1 Flash | Qwen 3.8 Flash |
|---|---|---|---|
| Avg turns / SQL calls per run | 3.095 / 1.091 | 5.422 / 3.583 | 4.553 / 2.286 |
| Avg wall time per run | 8.587 s | 18.12 s | 41.448 s |
| Output tokens (final runs) | 977,364 | 2,879,026 | 2,241,167 |
| Cost of grid | $43.2272 at list price (Claude plan, not billed per call) | $1.214829 billed | $4.027174 billed |
| Billed cost logged at run time + looked up later | n/a | $0.295251 + $0.919578 | $4.014557 + $0.012617 |
| Attempts with no cost after lookup | 0 | 0 | 0 |
| Host that served every call | Anthropic | DeepInfra (5,793 generations) | Alibaba |

Smoke tests, leak tests and host probes are not in these figures. The Sonnet figure is Claude Code's list-price
estimate. The other two are OpenRouter bills, so the costs are not on the same basis. The "list price" figures in
the DeepSeek and Qwen `tables.json` files are Claude Code applying Anthropic prices to other models and mean nothing
for those models.

## 6. Gaps and inconsistencies across the runs

1. **Tool search setting differs between models.**
   - DeepSeek ran with `ENABLE_TOOL_SEARCH=false`, a harness change in PR 6. Qwen and Sonnet ran with Claude Code's
     default.
   - On Qwen, OpenRouter rejected each first request (deferred tools) and Claude Code retried. The retries were not
     billed.
   - Checked here: every run's init lists exactly `run_sql` and `submit_answer`. In the 3,744 final-run transcripts, no
     model ever called a tool-search tool, and every model called `run_sql` directly.
   - Not checked: the exact tool list sent to Anthropic for Sonnet is not logged.
   - A paper footnote is enough for this. The clean fix is to set it the same way for all providers in future runs.
2. **The three branches change `harness/harness.py` in three different ways.**
   - DeepSeek: generation id, tool search, deferred lookup. Qwen: generation id, cost from the stream, retry when a
     record is not ready. Sonnet: usage-limit refusals count as rate limits.
   - None of these changes touches questions, prompts, context, scoring or settings, apart from item 1.
   - PRs 6, 9 and 10 will conflict on this file when merged. The harness should be reconciled in one PR first.
3. **The run database byte hash differs between models** (`run_db_sha256`).
   - Each session rebuilt DuckDB, and the file bytes are not deterministic. The pilot rebuilds also had different
     hashes.
   - Each session printed `ANSWER KEYS REPRODUCE` on its own build, so the answers are the same. The file bytes are
     not.
   - Recommendation: add a content checksum (row counts and column sums) for future runs.
4. **Sonnet go criterion 5 (harness failures under 5%) reads 1,068/2,316 (46.1%).**
   - Every one of those rows is the Claude plan's "you've hit your 5-hour limit" refusal.
   - Without them it is 0 harness failures. The 534 affected runs all finished as attempt 3.
   - Because of the stop, Sonnet's questions q56-q100 ran between about 2.5 and 6 hours after the rest. Conditions are balanced
     within that batch (132-135 runs each), so the condition comparison is not confounded.
5. **Go criterion 1 in each `tables.json` says "45/45".**
   - `summarize.py` reads the pilot's `ground_truth_check.json`. The full-run check
     (`ground_truth_check_full.json`) covers the other 48 answerable questions, also with 0 disagreements.
   - The true figure is 93/93. This is a reporting bug in `summarize.py`, not a data problem.
6. **Go criterion 7 (usage recorded) fails for DeepSeek and Qwen only because of where cost was logged.**
   - DeepSeek: 860 attempts got their cost from the deferred lookup and backfill files.
   - Qwen: 4 attempts got their cost from `cost_backfill.json`.
   - After those lookups, every attempt has a billed cost. `runs.jsonl` was never edited.
7. **Go criterion 4 (at least 80% of wrong answers match a catalogued alternative) fails for all three models.**
   - Pre-registered alternatives explain 35.6% of wrong answers. Adding the alternatives first observed in pilot run 3
     brings it to 76.2%.
   - Those observed alternatives come from Sonnet's own pilot answers, so they fit Sonnet best: Sonnet has 6 "other",
     Qwen has 71.
   - Qwen's "other" answers cluster in orders (16), repeat purchase rate (16), average order value (10) and late
     shipment rate (10). 14 of Qwen's wrong answers are the format near misses from section 4.2.
   - In the paper, report the pre-registered figure as the primary one.
8. **Hosts.**
   - DeepSeek's own host was refused by the account's data policy, so a third-party fp8 host (DeepInfra) served it.
     The runbook preferred the model's own lab as the host.
   - Alibaba lists Qwen's quantization as "unknown".
   - Both hosts were pinned with fallbacks off. Every logged call shows the pinned host.
9. **Interruptions that did not lose runs.**
   - DeepSeek's grid was stopped at session 447 to switch to the deferred cost lookup. 2 sessions that were in flight
     were killed and rerun.
   - Qwen hit 219 upstream 429 responses from Alibaba, 2 rate-limited attempts (both retried), and 3 relay connection
     resets. The sessions with resets still finished.
   - The first 52 Qwen records were logged before the stream-cost fix. That changes only how cost was recorded.
10. **Tool-name errors on Qwen.**
    - Qwen sometimes called tools by the wrong name: 290 calls to an unprefixed `submit_answer`, plus a few garbled
      names and 1 `WebSearch`.
    - The sandbox refused each one, and the model then used the right tool.
    - This is model behaviour, not a harness fault. It may explain some of Qwen's longer runs.

11. **Claude Code version changed during the Sonnet run.**
    - 459 of Sonnet's 1,248 final runs ran on Claude Code 2.1.347. All other runs, for every model, used 2.1.346.
    - The 2.1.347 runs are part of the batch rerun after the usage-limit stop. They are balanced across conditions
      (C0, C1 and C2spec 114 each, C2 117), so the condition comparison is not confounded.
    - The system prompt, context and tool hashes are the same as in the other runs. Any difference from the version
      change would come from Claude Code's own built-in instructions, which are not hashed. Version per run is in
      `reports/final/claude_code_versions.json` (`scoring/cc_versions_full.py`).

## 7. Go criteria, consolidated

| # | Criterion | Sonnet | DeepSeek | Qwen |
|---|---|---|---|---|
| 1 | Hand SQL = compiled SQL | pass, 93/93 (see 6.5) | pass | pass |
| 2 | C0 agreement with BI-own 20-85% | pass, 51.3% | pass, 43.0% | pass, 51.6% |
| 3 | At least 4 axes in attribution | pass, 6 | pass, 8 | pass, 6 |
| 4 | At least 80% of wrong answers match a pre-registered alternative | fail, 62/146 | fail, 59/167 | fail, 49/165 |
| 5 | Harness failures under 5% | fail as logged (46.1%); 0 apart from usage-limit refusals | pass, 0 | pass, 0 |
| 6 | Leak test | pass | pass | pass |
| 7 | Usage recorded | pass | fail in runs.jsonl; complete with the lookups (6.6) | fail in runs.jsonl; complete with the lookups (6.6) |

## 8. Suggested next steps (not done; for Sandeep to decide)

- Reconcile the three harness changes into one PR on main, with `ENABLE_TOOL_SEARCH` set the same way for every
  provider. Then merge the run data from PRs 6, 9 and 10.
- Fix criterion 1 in `summarize.py` so it reads both ground-truth files. Decide whether criterion 5 should leave out
  usage-limit refusals. Both are scoring changes that need your approval.
- Decide whether the paper should report the format and sign near misses (section 4.2) as a secondary, lenient score.
  The primary score should stay as it is.
- Because Sonnet is at the ceiling, separating C1, C2spec and C2 needs harder questions or a weaker model. This
  dataset cannot separate them.
