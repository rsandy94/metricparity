"""Re-query OpenRouter generation records that the harness could not fetch during the run.

Why: during the grid, OpenRouter's /api/v1/generation sometimes answered 404 for a valid gen- id for longer than the
harness's ~20 s retry window; the same ids resolve minutes later. The harness logged these as failed (not filled in).
This script takes each failed id from generations_deferred.jsonl (the harness's --or-lookup later thread) when it is
there, else asks OpenRouter again, and writes the result to a separate file. runs.jsonl is not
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
    # results already found by the harness's --or-lookup later thread (generations_deferred.jsonl next to runs.jsonl)
    found = {}
    dpath = os.path.join(os.path.dirname(runs_path), "generations_deferred.jsonl")
    if os.path.exists(dpath):
        for l in open(dpath):
            for g in json.loads(l).get("generations") or []:
                if g.get("ok"): found[g["id"]] = g
    n_runs = n_ids = n_deferred = n_fixed = 0; logged = completed = 0.0; n_att = n_att_missing = 0
    with open(out_path, "w") as out:
        for line in open(runs_path):
            r = json.loads(line); n_att += 1
            gens = r.get("generations") or []
            if not any(not g.get("ok") for g in gens):
                logged += r.get("provider_cost_usd") or 0; continue
            n_runs += 1
            new = []
            for g in gens:
                if g.get("ok"): new.append(g); continue
                n_ids += 1
                if g["id"] in found: n_deferred += 1; new.append(dict(found[g["id"]], from_deferred_lookup=True)); continue
                g2 = lookup(g["id"], key, ctx); n_fixed += g2["ok"]; new.append(g2)
            ok = all(g.get("ok") for g in new)
            cost = round(sum(g["total_cost"] or 0 for g in new), 6) if ok else None
            if cost is None: n_att_missing += 1
            else: completed += cost
            out.write(json.dumps(dict(run_id=r["run_id"], attempt=r.get("attempt"), generations=new,
                                      served_by=sorted({g["provider_name"] for g in new if g.get("provider_name")}),
                                      provider_cost_usd=cost, still_missing=sum(not g.get("ok") for g in new))) + "\n")
    print(f"attempts: {n_att}; with a missing lookup in runs.jsonl: {n_runs}; generation ids missing: {n_ids}; "
          f"found by the deferred thread: {n_deferred}; re-queried and resolved now: {n_fixed}; still missing: {n_ids - n_deferred - n_fixed}")
    print(f"billed cost (OpenRouter total_cost): logged in runs.jsonl ${round(logged, 6)} + completed here ${round(completed, 6)} "
          f"= ${round(logged + completed, 6)}; attempts still without a full cost: {n_att_missing}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
