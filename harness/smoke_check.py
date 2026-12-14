"""Smoke check for one model before any scored run. Reads runs/<tag>/runs.jsonl written by
  python harness/harness.py --grid main --ids q01,q02,q03 --conds C2 --reps 1 --tag <tag>_smoke --model ... --provider ...
and checks mechanics only (no scoring): every session started with exactly the two MCP tools, ended normally,
submitted an answer, and (OpenRouter) was served by one host whose cost was returned. Exit code 1 on any failure.
Usage: python harness/smoke_check.py runs/<tag>_smoke/runs.jsonl
"""
import json, sys

recs = [json.loads(l) for l in open(sys.argv[1])]
problems = []
for r in recs:
    rid = f"{r['run_id']} a{r['attempt']}"
    if not r["init_ok"]: problems.append(f"{rid}: tools/MCP at start were {r['tools']} {r['mcp_status']}")
    if r["status"] != "ok": problems.append(f"{rid}: status {r['status']} {r.get('harness_failure_reason') or ''} {r.get('result_text', '')[:120]}")
    if r.get("answer") is None: problems.append(f"{rid}: no submit_answer call")
    if r.get("provider") == "openrouter":
        if not r.get("served_by"): problems.append(f"{rid}: OpenRouter did not report a host")
        if r.get("provider_cost_usd") is None: problems.append(f"{rid}: OpenRouter cost missing")
hosts = sorted({h for r in recs for h in (r.get("served_by") or [])})
pinned = sorted({h for r in recs for h in (r.get("provider_only") or [])})
norm = lambda x: "".join(ch for ch in x.lower() if ch.isalnum())
if pinned and hosts and not all(any(norm(h).startswith(norm(p)) or norm(p).startswith(norm(h)) for p in pinned) for h in hosts):
    problems.append(f"served by {hosts}, but the run pinned {pinned}")
if len(hosts) > 1: problems.append(f"served by more than one host {hosts}: host pinning is not working")
print(f"{len(recs)} sessions; model(s) {sorted({r['model'] for r in recs})}; hosts {hosts or 'n/a'}; "
      f"turns {[r['num_turns'] for r in recs]}; sql calls {[r['sql_calls'] for r in recs]}")
print("SMOKE PASSED" if not problems else "SMOKE FAILED:\n  " + "\n  ".join(problems))
sys.exit(1 if problems else 0)
