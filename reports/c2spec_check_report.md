# C2spec check — does the contract help without its SQL?

Small test, not a paper result. Numbers: `reports/c2spec_compare.json` (script `scoring/c2spec_compare.py`) and `reports/pilot_tables.json`. Scoring rules unchanged by me; the merged main (PRs 1-2) changed scoring, noted below.

## What ran
150 sessions, arm C2spec (contract `contract/v1_spec.yaml`, same contract with the SQL removed), 50 questions x 3 reps, same model, prompt, flags and run DB content as run 3. 0 harness failures, 0 turn-cap hits, 0 missing submissions. Cost $5.25 list price (cap was $10). Leak test on the current harness (C0/C1/C2/C2spec): 8/8 passed, positive control passed.

## Important comparability note
After run 3, main replaced q45 (it is now "late shipment rate in Q4 2002"). Run-3 C0/C1/C2 answered the OLD q45, so their q45 rows are not comparable. The like-for-like table drops q45 for every arm (44 questions x 3 reps = 132 runs). Run 3's C1/C2/C0 were not re-run.

## Results (44 questions x 3 reps = 132 answerable runs per arm)
| | correct 0.1% | 1% | 5% | agrees BI-own (independent) | agrees BI-stress | wrong | all-3-reps-correct / mixed / all-wrong (of 44 cells) |
|---|---|---|---|---|---|---|---|
| C0 | 64 | 71 | 77 | 73 | 64 | 63 | 20 / 2 / 22 |
| C1 glossary | 130 | 130 | 132 | 121 | 87 | 2 | 43 / 1 / 0 |
| **C2spec** | **132** | **132** | **132** | 123 | 90 | 0 | 44 / 0 / 0 |
| C2 contract+SQL | 132 | 132 | 132 | 123 | 87 | 0 | 44 / 0 / 0 |

Wrong answers: all 63 C0 and both C1 wrong answers (q08 reps 1 and 3, matched to the NULL-price alternative `rowwise_null_price`) match a catalogued alternative under the extended frozen catalog. C2spec and C2: none.
Out-of-scope refusals: 15/15 in every arm. As scored on all 45 questions: C2spec 135/135, C1 130/135, C2 132/135, C0 64/135 (the C1/C2 misses beyond q08 are the old q45 answers).
Cost: C2spec $5.25 for 150 sessions (avg 3.0 turns, 1.0 SQL calls); run 3 C1 $4.54, C2 $5.95.

## Reading
On this test the contract without SQL did as well as the contract with SQL (132/132 each) and slightly better than the glossary (130/132), where the only glossary misses were two q08 runs. C2spec is closer to C2 than to C1, but the C1-vs-C2spec gap is 2 runs out of 132, one question, so it is not a strong separation. Combined with the run-3 finding that most of the benefit comes from having definitions at all, SQL inside the contract is not what drives the result on these 12 metrics. Caveats: one model, one sample set of 3 reps, same-author questions, run-3 arms not re-run on the same day, the drift arm was not run for C2spec, and the agent-vs-independent-BI-own gap (123/132 for C2spec) comes from the BI-own picks, not from agent error.

## Not done
No full run, no scoring change, no design change. PR left open, not merged.
