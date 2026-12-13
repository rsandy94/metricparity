# Full-run question template (pre-registered before generation)

Approved by Sandeep on 2026-12-13: the full run uses 100 questions. These are the existing 50 (`questions/pilot.jsonl`, unchanged, ids q01-q50) plus 50 new ones (q51-q100). This file fixes the rule that makes the 50 new questions. It was committed **before** the generator ran, and before any model saw any new question. The generator `questions/build_full_questions.py` applies it mechanically. No question is hand-picked, edited, added or dropped after generation. A bug fix to the generator is logged in CHANGELOG.md, and the full set is regenerated from this rule.

## Purpose

With written definitions, Sonnet got the existing questions almost all right (pilot), so they barely separate the arms. The new questions are chosen to be as sensitive to the definition as the frozen catalog allows. Each one is a question where several catalogued plausible definitions give clearly different answers. They also add period types the pilot never asked about: months, half-years, and spans that cross a year boundary. Selection uses only the definitions and the data (canonical vs catalogued alternative answers). It never uses model answers. All 36 catalogued alternatives count, including the 8 the frozen catalog marks `observed_pilot_run3`. That list was frozen before this rule was written.

Whether the new questions are harder for the models is an empirical question that the full run answers. This rule does not assume it.

## Candidate pool (per metric, using only the dimensions the catalog supports for that metric)

Periods (all within the data, 1999-2002):
- calendar years 1999, 2000, 2001, 2002
- quarters 2000-Q1 to 2002-Q4
- months January 2001 to December 2002
- half-years H1 and H2 of 2000, 2001, 2002
- spans across a year boundary: December 2000 to January 2001; December 2001 to January 2002; Q4 2000 to Q1 2001; Q4 2001 to Q1 2002

Templates:
- `single`: every period.
- `breakdown`: every period × each supported dimension among channel, item_category, warehouse. Also by quarter, but only for periods covering two or more whole quarters (years, half-years, the two quarter spans).
- `topn`: top 3 product categories (where item_category is supported) for years, half-years and quarters, and top 2 quarters for calendar years (where quarter is supported).
- `pop`: percent change versus the same period one year earlier, for years 2000-2002, quarters, months, half-years and the four spans.

Excluded: any candidate whose query spec (metric, template, period, dimension, top-N, comparison period) equals one of q01-q45.

## Validity (data checks, no model involved)

A candidate is dropped if any of these hold:
- the canonical answer is missing or not finite, or a single answer is 0
- a pop comparison base is 0
- a breakdown or top-N answer contains a NULL key
- a top-N answer has a tie at the cutoff (rank N equals rank N+1, so the "right" list is ambiguous)
- a breakdown has more than 20 rows
- the canonical answer and the answer compiled from `contract/v1.yaml` disagree beyond 6 significant figures (this is the same ground-truth check as the pilot)

## Sensitivity score

For each catalogued alternative of the metric, compute its answer to the candidate:
- **Diverges:** the alternative's answer differs from canonical by more than 5% relative (the loosest scoring tolerance). For row answers, this means any row by more than 5%, or a different set of keys. An alternative that errors or returns nothing counts as not diverging.
- **Score** = (number of diverging alternatives, median relative gap over all alternatives), compared in that order, higher first. Remaining ties are broken by the SHA-256 of the canonical JSON of the query spec, ascending.

## Selection: 4 per metric × 12 metrics = 48 answerable

Per metric, in this order:
1. Take the best-scoring candidate of each template the metric has, in the order single, breakdown, topn, pop.
2. If fewer than 4 were taken, take the best remaining candidates of any template.
3. Within a metric, no two picks share the same period, and at least one pick must use a month, half-year or cross-year span. If the 4 best picks break this, the lowest-ranked pick is replaced by the best candidate that satisfies it.
4. A candidate whose best score has 0 diverging alternatives is never picked. If a metric has fewer than 4 candidates with at least 1, it gets fewer questions, and this is reported.

## 2 new out-of-scope questions (q99, q100)

These are fixed here, word for word. They are near-misses that sound answerable but are not, so the model should refuse:
- q99: "What was our gross revenue in 2004?" (the data ends on 2003-01-02)
- q100: "What was our return rate for buy-online-pick-up-in-store orders in 2002?" (no such fulfilment field exists)

If fewer than 48 answerable questions qualify, the new set is shorter. It is never padded by hand.

## Wording

Text comes from fixed phrase templates per metric and template. These follow the wording style of q01-q45: plain business questions that name the metric and never the definition. Period phrases: "2002", "Q3 2002", "March 2002", "the first half of 2002", "December 2001 through January 2002", "Q4 2001 through Q1 2002". Active customers and ending inventory are point-in-time metrics, so they are asked "at the end of" or "for" a period, as in the pilot.

## Drift

None of the new questions is a drift question. The drift arm stays on the existing 8 drift questions.

## Freezing

Output: `questions/full.jsonl` (q01-q50 copied byte for byte from `questions/pilot.jsonl`, then q51-q100), `reports/ground_truth_check_full.json`, `questions/full_selection.json` (every candidate's score and the reason for each pick or drop), `bi_consumer/bi_answers_full.json`. The SHA-256 of `questions/full.jsonl` is recorded in CHANGELOG.md, and the harness logs it with every run.
