"""Mutually exclusive breakdown of the wrong main-grid answers (post-hoc; primary scores unchanged).
Precedence: A catalogued alternative (exact, primary attribution) > B d_qoy defect (SQL used d_qoy/d_quarter_name AND the number
matches a d_qoy-bucketed reference, exact or after rounding) > C rounding only (matches expected or an alternative once rounding is
allowed, no d_qoy use) > D uncatalogued definition (manual label from the model's own definition_used) > E unexplained.
Manual labels were assigned by reading definition_used; they are listed here so they can be audited."""
import json, os, re, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL = {
 "q05__C0__r1": "net_paid without netting returns (uncatalogued A2xA3 combination); also used d_qoy",
 "q06__C0__r1": "net_paid without netting returns (uncatalogued A2xA3 combination)",
 "q07__C0__r1": "net_paid without netting returns (uncatalogued A2xA3 combination); also used d_qoy",
 "q08__C0__r1": "net_paid without netting returns (uncatalogued A2xA3 combination)",
 "q31__C0__r1": "new customers from customer.c_first_sales_date_sk (uncatalogued)",
 "q40__C0__r1": "active = any purchase in the calendar quarter, not trailing window (uncatalogued A6 variant); also used d_qoy",
 "q41__C0__r1": "active = any purchase in the calendar quarter, not trailing window (uncatalogued A6 variant)",
 "q43__C0__r1": "late = more than 30 days (assumed; catalogued thresholds are 3 and 14)",
 "q44__C0__r1": "late = more than 30 days (assumed; catalogued thresholds are 3 and 14)",
 "q45__C0__r1": "late = more than 30 days (assumed; catalogued thresholds are 3 and 14)",
}
ph = json.load(open(f"{R}/reports/posthoc_qoy.json"))["runs"]
out, c = [], collections.Counter()
for o in ph:
    t = open(f"{R}/runs/sql_logs/{o['run_id']}__a1.jsonl").read()
    used_qoy = bool(re.search(r"d_qoy|d_quarter_name|d_quarter_seq", t))
    qoy_match = bool(o["qoy_shadow_matches"] or any(m.startswith("qoy") for m in o["rounding_aware_matches"]))
    if o["prior_attribution"] != ["other"]: cat = "A_catalogued_alternative"
    elif used_qoy and qoy_match: cat = "B_d_qoy_quarter_defect"
    elif o["rounding_aware_matches"]: cat = "C_rounding_only"
    elif o["run_id"] in MANUAL: cat = "D_uncatalogued_definition"
    else: cat = "E_unexplained"
    c[cat] += 1
    out.append(dict(run_id=o["run_id"], category=cat, used_d_qoy=used_qoy, note=MANUAL.get(o["run_id"])))
by_cond = collections.defaultdict(collections.Counter)
for o in out: by_cond[o["run_id"].split("__")[1]][o["category"]] += 1
json.dump(dict(total_wrong=len(out), counts=dict(sorted(c.items())), by_condition={k: dict(v) for k, v in by_cond.items()}, runs=out),
          open(f"{R}/reports/wrong_answer_breakdown.json", "w"), indent=1)
print(json.dumps(dict(total=len(out), counts=dict(sorted(c.items())), by_condition={k: dict(sorted(v.items())) for k, v in sorted(by_cond.items())}), indent=1))
print("E:", [o["run_id"] for o in out if o["category"].startswith("E")])
print("C:", [o["run_id"] for o in out if o["category"].startswith("C")])
print("manual labels that fell into earlier categories:", [r for r in MANUAL if next(o for o in out if o["run_id"]==r)["category"][0] != "D"])
