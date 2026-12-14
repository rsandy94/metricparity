"""Re-query OpenRouter generation records that the harness could not fetch during the run.

Why: during the grid, OpenRouter's /api/v1/generation sometimes answered 404 for a valid gen- id for longer than the
harness's ~20 s retry window; the same ids resolve minutes later. The harness logged these as failed (not filled in).
This script asks OpenRouter again for every failed id and writes what it returns to a separate file. runs.jsonl is not
modified. Nothing is estimated: an id that still fails is written as failed.

Usage: python -I reports/deepseek_v4_1_flash/backfill_generations.py runs/deepseek_v4_1_flash/runs.jsonl \
           runs/deepseek_v4_1_flash/generations_backfill.jsonl
Output: one line per run with any failed lookup:
  {"run_id", "attempt", "generations": [...as logged, failed ones replaced by the new lookup...],
   "served_by", "provider_cost_usd" (null unless every generation of the run is now known), "still_missing"}
"""
import json, os, sys, time, urllib.request, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "harness"))
from or_relay import ssl_context

FIELDS = ("provider_name", "model", "total_cost", "native_tokens_prompt", "native_tokens_completion",
          "native_tokens_reasoning", "native_tokens_cached", "finish_reason", "cache_discount")

def lookup(gid, key, ctx, tries=4):
    rec = dict(id=gid, ok=False)
    for i in range(tries):
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/generation?id=" + gid, headers={"Authorization": f"Bearer {key}"})
            d = json.load(urllib.request.urlopen(req, timeout=30, context=ctx)).get("data") or {}
            return dict(id=gid, ok=True, backfilled=True, **{k: d.get(k) for k in FIELDS})
        except (urllib.error.URLError, ValueError, TimeoutError) as e:
            rec["error"] = str(e)[:200]; time.sleep(2 * (i + 1))
    return rec

def main(runs_path, out_path):
    key, ctx = os.environ["OPENROUTER_API_KEY"], ssl_context()
    n_runs = n_ids = n_fixed = 0
    with open(out_path, "w") as out:
        for line in open(runs_path):
            r = json.loads(line)
            gens = r.get("generations") or []
            if not any(not g.get("ok") for g in gens): continue
            n_runs += 1
            new = []
            for g in gens:
                if g.get("ok"): new.append(g); continue
                n_ids += 1
                g2 = lookup(g["id"], key, ctx); n_fixed += g2["ok"]; new.append(g2)
            ok = all(g.get("ok") for g in new)
            out.write(json.dumps(dict(run_id=r["run_id"], attempt=r.get("attempt"), generations=new,
                                      served_by=sorted({g["provider_name"] for g in new if g.get("provider_name")}),
                                      provider_cost_usd=round(sum(g["total_cost"] or 0 for g in new), 6) if ok else None,
                                      still_missing=sum(not g.get("ok") for g in new))) + "\n")
    print(f"runs with a failed lookup: {n_runs}; generation ids re-queried: {n_ids}; now resolved: {n_fixed}; still missing: {n_ids - n_fixed}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
