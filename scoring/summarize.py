"""Score all runs and compute the pilot tables + go criteria.
Reads runs/runs.jsonl, questions/pilot.jsonl, bi_consumer/bi_answers.json, reports/leak_test.json (if present).
Writes runs/scored.jsonl and reports/pilot_tables.json; prints a text summary. Counts only: no conclusions here.
"""
import json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scoring.score import score_run

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AXES = [f"A{i}" for i in range(1, 13)]   # A12 added after pilot run 3

def load_jsonl(p): return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

def final_records(attempts):
    by = collections.defaultdict(list)
    for r in attempts: by[r["run_id"]].append(r)
    out = []
    for rid, rs in by.items():
        rs.sort(key=lambda r: r["attempt"])
        good = [r for r in rs if not r["harness_failure"] and r["status"] != "rate_limited"]
        out.append(good[-1] if good else rs[-1])
    return out

def main(log=f"{R}/runs/runs.jsonl", questions=f"{R}/questions/pilot.jsonl", bi_path=f"{R}/bi_consumer/bi_answers.json"):
    """Pilot runs 1-3 must be scored with the archived question set and BI answers (q45 was replaced afterwards):
    python scoring/summarize.py runs/runs.jsonl questions/archive/pilot_runs1-3.jsonl bi_consumer/archive/bi_answers_runs1-3.json"""
    tag = os.path.basename(log)[:-6]
    sfx = "" if tag == "runs" else f"_{tag}"
    # full run: runs/<model tag>/runs.jsonl -> runs/<tag>/scored.jsonl, reports/<tag>/tables.json, reports/<tag>/leak_test.json
    parent = os.path.basename(os.path.dirname(os.path.abspath(log)))
    per_model = tag == "runs" and parent != "runs"
    scored_path = f"{os.path.dirname(os.path.abspath(log))}/scored.jsonl" if per_model else f"{R}/runs/scored{sfx}.jsonl"
    rep_dir = f"{R}/reports/{parent}" if per_model else f"{R}/reports"
    tables_path = f"{rep_dir}/tables.json" if per_model else f"{R}/reports/pilot_tables{sfx}.json"
    os.makedirs(rep_dir, exist_ok=True)
    attempts = load_jsonl(log)
    qs = {q["id"]: q for q in load_jsonl(questions)}
    bi = json.load(open(bi_path))
    cat = {}
    import yaml
    for m in yaml.safe_load(open(f"{R}/catalog/metrics.yaml"))["metrics"]:
        for a in m["alternatives"]: cat[(m["id"], a["id"])] = a["axes"]
    def axes_of(q, alt): return cat[(q["metric_id"].split(":")[1], alt)]

    finals = final_records(attempts)
    scored = []
    for r in finals:
        q = qs[r["question_id"]]
        worlds = ["v2"] if r["arm"] == "drift" else ["v1"]
        for w in worlds: scored.append(score_run(r, q, bi, w))
        if r["arm"] == "main" and r["condition"] == "C1" and q["drift"]:       # stale-glossary arm of the drift test
            s = score_run(r, q, bi, "v2"); s["arm"] = "drift_stale"; scored.append(s)
    with open(scored_path, "w") as f:
        for s in scored: f.write(json.dumps(s) + "\n")

    def count(rows, **kw):
        return sum(1 for s in rows if all(s.get(k) == v for k, v in kw.items()))
    per_cond = {}
    present = {s["condition"] for s in scored if s["arm"] == "main"}
    for c in [c for c in ("C0", "C1", "C2spec", "C2") if c in present]:
        rows = [s for s in scored if s["arm"] == "main" and s["condition"] == c]
        ans = [s for s in rows if s["answerable"]]; oos = [s for s in rows if not s["answerable"]]
        per_cond[c] = dict(
            runs=len(rows), answerable_runs=len(ans), oos_runs=len(oos),
            correct_0_1pct=count(ans, **{"correct_0.001": True}), correct_1pct=count(ans, **{"correct_0.01": True}),
            correct_5pct=count(ans, **{"correct_0.05": True}),
            agrees_bi_own=count(ans, agrees_bi_own=True), agrees_bi_contract=count(ans, agrees_bi_contract=True),
            agrees_bi_stress=count(ans, agrees_bi_stress=True),
            correct_refusals_oos=count(oos, correct_refusal=True), false_refusals_answerable=count(ans, false_refusal=True),
            turn_cap_hits=count(rows, turn_cap_hit=True), no_submission=count(rows, no_submission=True),
            harness_failures=count(rows, harness_failure=True), unit_x100_diagnostic=count(ans, unit_x100=True))
    drift = {}
    drift_arms = [("drift_stale", None)] + [("drift", c) for c in sorted({s["condition"] for s in scored if s["arm"] == "drift"})]
    for arm, dc in drift_arms:
        rows = [s for s in scored if s["arm"] == arm and (dc is None or s["condition"] == dc)]
        arm = arm if dc is None else f"drift_{dc}"
        drift[arm] = dict(runs=len(rows), correct_vs_v2_0_1pct=count(rows, **{"correct_0.001": True}),
                          agrees_bi_own=count(rows, agrees_bi_own=True), agrees_bi_contract_v2=count(rows, agrees_bi_contract=True),
                          harness_failures=count(rows, harness_failure=True))
    # attribution (main grid, wrong answers)
    wrong = [s for s in scored if s["arm"] == "main" and s.get("wrong")]
    axis_ct, alt_ct, other = collections.Counter(), collections.Counter(), 0
    for s in wrong:
        q = qs[s["question_id"]]
        if s["attribution"] == ["other"]: other += 1; continue
        seen = set()
        for a in s["attribution"]:
            alt_ct[(q["metric_id"].split(":")[1] + "." + a)] += 1
            seen.update(axes_of(q, a))
        for ax in seen: axis_ct[ax] += 1
    matched_wrong = len(wrong) - other
    # criterion 4 as briefed counts only the pre-registered catalog; observed-in-pilot alternatives are reported apart
    other_pre = sum(1 for s in wrong if s.get("attribution_preregistered", s["attribution"]) == ["other"])
    matched_pre = len(wrong) - other_pre
    # go criteria
    c0 = [s for s in scored if s["arm"] == "main" and s["condition"] == "C0" and s["answerable"] and not s["harness_failure"]]
    c0_agree = (sum(1 for s in c0 if s["agrees_bi_own"]) / len(c0)) if c0 else None
    gt = json.load(open(f"{R}/reports/ground_truth_check.json"))
    leak = json.load(open(f"{rep_dir}/leak_test.json")) if os.path.exists(f"{rep_dir}/leak_test.json") else None
    n_att = len(attempts); n_hf = sum(1 for a in attempts if a["harness_failure"])
    def cost(r): return r.get("provider_cost_usd") if r.get("provider", "anthropic") == "openrouter" else r.get("cost_usd")
    usage_ok = bool(finals) and all(r.get("usage", {}).get("output_tokens") is not None and cost(r) is not None for r in finals if not r["harness_failure"])
    crit = {
        "1_hand_vs_compiled_agree": dict(passed=gt["n_disagree"] == 0, value=f"{gt['n_answerable'] - gt['n_disagree']}/{gt['n_answerable']} agree"),
        "2_c0_agreement_with_bi_own_20_85pct": dict(passed=(c0_agree is not None and 0.20 <= c0_agree <= 0.85), value=None if c0_agree is None else round(100 * c0_agree, 1)),
        "3_at_least_4_axes_in_attribution": dict(passed=len(axis_ct) >= 4, value=f"{len(axis_ct)} axes: {sorted(axis_ct)}"),
        "4_at_least_80pct_wrong_match_catalogued_alt": dict(passed=(matched_pre / len(wrong) >= 0.8) if wrong else None,
                                                        value=f"{matched_pre}/{len(wrong)} wrong answers matched a pre-registered alternative; {matched_wrong}/{len(wrong)} including observed-in-pilot alternatives"),
        "5_harness_failures_under_5pct": dict(passed=(n_att > 0 and n_hf / n_att < 0.05), value=f"{n_hf}/{n_att} attempts ({100 * n_hf / max(n_att, 1):.1f}%)"),
        "6_leak_test_passed": dict(passed=(leak or {}).get("passed"), value="no leak_test.json yet" if leak is None else leak.get("summary")),
        "7_usage_recorded": dict(passed=usage_ok, value=f"{len(finals)} final runs"),
    }
    done = [r for r in finals if not r["harness_failure"]]
    def avg(k): 
        v = [r[k] for r in done if r.get(k) is not None]; return round(sum(v) / len(v), 3) if v else None
    usage = dict(final_runs=len(finals), attempts=n_att, total_cost_usd_list_price=round(sum(r.get("cost_usd") or 0 for r in finals), 3),
                 avg_cost_usd=avg("cost_usd"), avg_wall_s=avg("wall_s"), avg_turns=avg("num_turns"), avg_sql_calls=avg("sql_calls"),
                 provider_billed_cost_usd=round(sum(r.get("provider_cost_usd") or 0 for r in attempts), 4) if any(r.get("provider") == "openrouter" for r in attempts) else None,
                 provider_cost_missing_attempts=sum(1 for r in attempts if r.get("provider") == "openrouter" and r.get("provider_cost_usd") is None),
                 served_by=sorted({h for r in attempts for h in (r.get("served_by") or [])}) or None,
                 models=sorted({r.get("model") for r in attempts}),
                 total_wall_s=round(sum(r.get("wall_s") or 0 for r in attempts), 1),
                 tokens={k: sum((r.get("usage") or {}).get(k) or 0 for r in finals) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")})
    rl = sorted([(r["started_at"], r["rate_limit_utilization"]) for r in attempts if r.get("rate_limit_utilization")])
    usage["subscription_utilization_first_last_observed"] = dict(first=rl[0][1] if rl else None, last=rl[-1][1] if rl else None,
        note="account-wide (includes other use of the same login); five_hour and seven_day windows as reported by the CLI")
    tables = dict(per_condition=per_cond, drift=drift, attribution=dict(wrong_answers=len(wrong), matched=matched_wrong, other=other, matched_preregistered=matched_pre,
                  by_axis={a: axis_ct.get(a, 0) for a in AXES}, by_alternative=dict(alt_ct)), go_criteria=crit, usage=usage)
    json.dump(tables, open(tables_path, "w"), indent=1)
    print(json.dumps(tables, indent=1))

if __name__ == "__main__":
    main(*sys.argv[1:])
