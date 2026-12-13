# MetricParity pilot: handoff for the planner (v2, includes the C2spec check)

Working benchmark name: MetricParity. Pilot only; nothing here is a paper result. Every number traces to `reports/pilot_tables.json`, `reports/c2spec_compare.json`, `reports/run3_breakdown.json` and the scripts in `scoring/` (repo `rsandy94/metricparity`, private; C2spec work is on branch `claude/c2spec-check`, PR 3, not merged).

## 1. Research idea
The same business metric (e.g. net revenue) gives different numbers on a BI dashboard and from an LLM agent, because each picks a different plausible definition. The paper measures how often and why they disagree, and whether shared written definitions (a glossary or a tool-neutral semantic-layer contract) make them agree.

## 2. Binding rules (from the brief)
1. Public data only (TPC-DS generated locally); no employer or company data, code, schemas or definitions.
2. Never invent, estimate or round results; every number comes from a logged run and a repo script; say what did not run.
3. The builder (Claude) never answers benchmark questions; all answers come from fresh, isolated model runs.
4. Log every run (model, time, settings, condition, prompt/context hash, tokens, cost, duration, turns, transcript, answer).
5. Pin versions. 6. Stop after the pilot; no full run and no design change without Sandeep's approval. 7. Repo stays private.
8. Never change questions to push results toward the hypothesis; log every change.

## 3. Setup
One model (claude-sonnet-5-5), TPC-DS SF1 (DuckDB 2.0.1), 12 metrics, 50 questions (45 answerable, 5 out of scope, 8 drift questions). Date columns of the dataset were repaired (TPC-DS generator defect in quarter labels and quarter sequence numbers).
Conditions: C0 DDL only; C1 DDL + glossary (about 500 words of prose); C2 DDL + contract with SQL (about 1,185 words YAML); C2spec DDL + contract without SQL (about 1,270 words, structured datasets, fields and lineage); C2v2 drift arm.
BI sides: BI-own (definitions chosen blind by an independent person; 11 of 12 canonical), BI-stress (pilot's four deliberate alternatives, kept as a labelled stress test), BI-contract (compiled from the contract).
Isolation: namespace sandbox run as root (documented deviation); leak test re-run on the current harness for C0/C1/C2/C2spec, 8/8 adversarial sessions leaked nothing, positive control passed.
Main merged after run 3 (PRs 1-2): C2spec arm, independent BI-own, period-over-period scoring rule, frozen extended catalog, new q45 ("late shipment rate in Q4 2002").

## 4. Latest small run: C2spec check (150 sessions, 3 reps x 50 questions, about $5.25 list price, 0 harness failures, 0 turn-cap hits)
Purpose: is the benefit from the contract itself or from the SQL inside it?
Like-for-like on 44 questions x 3 reps = 132 answerable runs per arm (q45 dropped for all arms, because it was replaced after run 3 and run-3 arms were not re-run):
| Arm | correct 0.1% | 5% | agrees BI-own | agrees BI-stress | wrong | cells all-correct / mixed / all-wrong (44) |
|---|---|---|---|---|---|---|
| C0 | 64 | 77 | 73 | 64 | 63 | 20 / 2 / 22 |
| C1 glossary | 130 | 132 | 121 | 87 | 2 | 43 / 1 / 0 |
| C2spec | 132 | 132 | 123 | 90 | 0 | 44 / 0 / 0 |
| C2 contract+SQL | 132 | 132 | 123 | 87 | 0 | 44 / 0 / 0 |
Out-of-scope refusals: 15/15 in every arm. All 63 C0 and both C1 wrong answers match a catalogued alternative (C1: two q08 runs, NULL-price alternative). Cost: C2spec $5.25; run-3 C1 $4.54, C2 $5.95.
Reading: C2spec lands next to C2, not near C1; SQL in the contract is not what drives the result. The C1-vs-C2spec gap is 2 runs on one question, not a strong separation. C2spec was not run on the drift arm.

## 5. Earlier results (run 3, 3 reps, 45 questions as then scored)
C0/C1/C2 correct at 0.1%: 64/133/135 of 135. Drift: contract v2 24/24; stale glossary 3/24 (all old q45, a flaw since fixed). Go criteria 3 (axes spanned) and 4 (wrong answers matching a catalogued alternative) failed at the time because the catalog missed definitions the agent actually used; the extended frozen catalog on main covers 65 of 68 of those post hoc.

## 6. Honest read: does it support the hypothesis?
Direction yes, proof no.
1. Giving the model written definitions does most of the work (DDL only 64/132 vs 130-132/132). Format (prose vs YAML) and SQL show little extra effect here.
2. Glossary and contract differ in information, not only format (500 vs 1,270 words; the contract adds field lineage and structure). Information parity was never audited, so a gap or a tie between them is not cleanly interpretable.
3. The test is saturated: once any definition is given accuracy is about 100%, so the current question set cannot separate arms.
4. BI-contract is compiled from the same contract the agent reads, so agreement with it is close to built in. The informative comparison is agent vs independent BI-own.
5. Same author wrote questions, catalog, contract and ground truth (BI-own picks are independent). One model, synthetic data, 12 metrics, no confidence intervals.

## 7. Candidate design directions surfaced (unevaluated, none approved)
- Fact-ID information-parity audit of the existing glossary and contract (no model runs), plus a pre-registered decision rule that treats a null as a result.
- Equal-information arms compiled from one fact sheet; glossary written by a different person.
- Independent authorship and sealed hash of questions and ground truth; red-team questions.
- BI-vs-BI disagreement as the noise floor (independent analysts or open-source engines configured without seeing the contract).
- Change propagation and drift tests; outcome-blind headroom items chosen by a rule on the definitions (not on observed results).
- More models (including weaker ones), mixed-effects statistics with confidence intervals.
Traps flagged: real company schemas (breaks the public-data rule), dropping questions based on observed outcomes, 200-metric scaling (confounds retrieval).

## 8. Open decisions for Sandeep
1. What the full run should test and cover (models, question count, BI setups): undefined.
2. Whether to audit glossary-vs-contract information parity first.
3. How to raise headroom without outcome-based question selection.
4. Whether C1/C2/C0 should be re-run on the current q45 and scoring so all arms share one version.
5. Diagnose the two q08 C1 misses (about 1.8% off the expected value).

## 9. Caveats
Single model, single sample set of 3 reps, rebuilt run database has a different file hash from run 3 but identical table contents (ground truth verifies with 0 differences). Cost differences between runs unexplained. Subscription utilisation about 0.
Versions: Claude Code 2.1.346, Python 3.13.18, DuckDB 2.0.1, mcp 1.30.0, PyYAML 6.0.4.
