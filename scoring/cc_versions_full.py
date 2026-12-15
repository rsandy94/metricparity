"""Claude Code version per final run, read from each run's transcript (runs/<tag>/transcripts, in the run PRs).
Also counts tool calls by name and runs that called a tool-search tool.
  python -I scoring/cc_versions_full.py [root containing runs/<tag>/transcripts ...]  -> reports/final/claude_code_versions.json"""
import gzip, json, os, re, sys, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from scoring.summarize import final_records
TAGS = ["sonnet_5_5", "deepseek_v4_1_flash", "qwen_3_8_flash"]

def main(*roots):
    roots = roots or (R,)
    out = {}
    for t in TAGS:
        d = next((f"{r}/runs/{t}/transcripts" for r in roots if os.path.isdir(f"{r}/runs/{t}/transcripts")), None)
        if d is None: out[t] = "transcripts not found"; continue
        fin = final_records([json.loads(l) for l in open(f"{R}/runs/{t}/runs.jsonl")])
        ver, by_cond, tools, ts_runs = collections.Counter(), collections.Counter(), collections.Counter(), 0
        for r in fin:
            used = set(); v = None
            for l in gzip.open(f"{d}/{r['run_id']}__a{r['attempt']}.jsonl.gz", "rt"):
                e = json.loads(l)
                if e.get("type") == "system" and e.get("subtype") == "init": v = e.get("claude_code_version")
                if e.get("type") == "assistant":
                    for c in (e.get("message") or {}).get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "tool_use": tools[c["name"]] += 1; used.add(c["name"])
            ver[v] += 1; by_cond[f"{v}:{r['condition']}"] += 1
            ts_runs += any("toolsearch" in u.lower().replace("_", "") for u in used)
        out[t] = dict(final_runs=len(fin), claude_code_version=dict(ver), version_by_condition=dict(sorted(by_cond.items())),
                      tool_calls_by_name=dict(tools.most_common()), final_runs_calling_a_tool_search_tool=ts_runs)
    os.makedirs(f"{R}/reports/final", exist_ok=True)
    json.dump(out, open(f"{R}/reports/final/claude_code_versions.json", "w"), indent=1)
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main(*sys.argv[1:])
