# Full run: runbook for each model session

Paste the section for one model into its own Claude Duet (cloud) session. The three sessions can run in parallel.
Scope approved so far: the current 50 questions (`questions/pilot.jsonl`). The ~50 extra template-written questions in the plan are **not approved yet**; do not write or run them.

## Rules (binding)
1. Never invent, estimate or round results. If something did not run, say so.
2. Log every run (the harness does this). Commit runs, transcripts, SQL logs and reports to the branch named below.
3. You are the builder, not the test subject. Never answer a benchmark question yourself.
4. Repo stays private. Never print, commit or paste the OpenRouter key.
5. Run only the commands below. Do not change questions, prompts, scoring or settings. Propose changes instead.
6. Stop and report at the cost cap, on a failed leak test, or on a failed smoke check.

## One-time environment setup (Sandeep, in the cloud environment settings)
- Network: add `openrouter.ai` to Allowed domains (only needed for the two OpenRouter sessions).
- Environment variable `OPENROUTER_API_KEY` = your OpenRouter key (OpenRouter sessions only). Keep a small balance on it.
- In OpenRouter, create one preset per model that pins a single host with fallbacks off, for example:
  - `mp-deepseek`: model DeepSeek V4.1 Flash, provider order = [DeepSeek], allow fallbacks = off
  - `mp-qwen`: model Qwen 3.8 Flash, provider order = [Alibaba], allow fallbacks = off
  Use the model's own lab as the host where offered, so the weights are not a third-party quantised copy. Record the preset settings (screenshot or JSON) in `reports/<tag>/preset.md`.

## Setup in each session
```
git fetch origin && git checkout main && git pull
bash harness/install_runner.sh          # same run DB build as run 3 (quarter columns repaired)
python -I harness/test_harness.py       # offline, must print "harness tests passed"
```

## Per model

| | Sonnet 5.5 | DeepSeek V4.1 Flash | Qwen 3.8 Flash |
|---|---|---|---|
| TAG | `sonnet_5_5` | `deepseek_v4_1_flash` | `qwen_3_8_flash` |
| MODEL | `claude-sonnet-5-5` | `@preset/mp-deepseek` | `@preset/mp-qwen` |
| PROVIDER | `anthropic` (your Claude plan) | `openrouter` | `openrouter` |
| CAP (USD) | 45 (list price; plan usage) | 25 | 12 |
| Branch | `full-run/sonnet_5_5` | `full-run/deepseek_v4_1_flash` | `full-run/qwen_3_8_flash` |

Set `M="--model MODEL --provider PROVIDER"` from the table, then:

1. **Smoke test (3 sessions).**
   `python harness/harness.py --grid main --ids q01,q02,q03 --conds C2 --reps 1 --tag TAG_smoke $M`
   `python harness/smoke_check.py runs/TAG_smoke/runs.jsonl`  → must print `SMOKE PASSED`. If it fails, stop and report the output.
2. **Leak test.** `python harness/leak_test.py --tag TAG $M` → `reports/TAG/leak_test.json` must say `"passed": true`. If not, stop.
3. **Full grid.** 50 questions × C0, C1, C2spec, C2 × 3 reps = 600 sessions, plus drift 8 questions × C2v2, C2specv2 × 3 reps = 48.
   `python harness/harness.py --grid all --conds C0,C1,C2spec,C2 --drift-conds C2v2,C2specv2 --reps 3 --workers 2 --tag TAG --max-cost CAP $M`
   If it stops on a rate limit, credit or the cap, rerun the same command later; finished runs are skipped. Do not raise the cap without Sandeep.
4. **Score.** `python -I scoring/summarize.py runs/TAG/runs.jsonl` → `runs/TAG/scored.jsonl`, `reports/TAG/tables.json`.
5. **Commit and push** to the branch in the table; open a PR to `main`; do not merge. In the PR body list: sessions run, harness failures, stops and why, hosts served (`served_by`), billed cost, and anything that did not run.

Estimated sessions per model: 648 (+3 smoke, +9 leak test). Cost estimates in the plan are estimates only; report the logged figures.
