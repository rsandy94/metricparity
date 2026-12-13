"""Mutually exclusive breakdown of the wrong main-grid answers (post-hoc; primary scores unchanged).

Final category = manual label from reports/manual_labels.json when present (assigned by reading each answer's definition_used and
verifying numbers with SQL; the file is the audit trail), otherwise the mechanical category:
  A_catalogued_alternative  primary attribution matched a catalogued alternative within 0.1%
  B_d_qoy_quarter_defect    SQL used d_qoy/d_quarter_name AND the number matches a d_qoy-bucketed reference (stock DB only)
  C_rounding_only...        right definition, number rounded
  D_uncatalogued_definition a definition the catalog lacks
  E_unexplained
Mechanical categories come from reports/posthoc_qoy.json. Disagreements between mechanical and final are printed.
Usage: python scoring/breakdown.py [--no-manual]
"""
import json, os, re, sys, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
use_manual = "--no-manual" not in sys.argv
manual = json.load(open(f"{R}/reports/manual_labels.json")) if use_manual and os.path.exists(f"{R}/reports/manual_labels.json") else {}
ph = json.load(open(f"{R}/reports/posthoc_qoy.json"))["runs"]
out, c, by_cond, diff = [], collections.Counter(), collections.defaultdict(collections.Counter), []
for o in ph:
    t = open(f"{R}/runs/sql_logs/{o['run_id']}__a1.jsonl").read()
    used_qoy = bool(re.search(r"d_qoy|d_quarter_name|d_quarter_seq", t))
    qoy_match = bool(o["qoy_shadow_matches"] or any(m.startswith("qoy") for m in o["rounding_aware_matches"]))
    if o["prior_attribution"] != ["other"]: mech = "A_catalogued_alternative"
    elif used_qoy and qoy_match: mech = "B_d_qoy_quarter_defect"
    elif o["rounding_aware_matches"]: mech = "C_rounding_only"
    else: mech = "E_unexplained"
    lab = manual.get(o["run_id"])
    final = lab["category"] if lab else mech
    if lab and lab["category"].split("_")[0] != mech.split("_")[0]: diff.append((o["run_id"], mech, final))
    c[final] += 1; by_cond[o["run_id"].split("__")[1]][final] += 1
    out.append(dict(run_id=o["run_id"], final_category=final, mechanical_category=mech, used_d_qoy=used_qoy, note=(lab or {}).get("note")))
json.dump(dict(total_wrong=len(out), counts=dict(sorted(c.items())), by_condition={k: dict(v) for k, v in by_cond.items()}, runs=out),
          open(f"{R}/reports/wrong_answer_breakdown.json", "w"), indent=1)
print(json.dumps(dict(total=len(out), counts=dict(sorted(c.items())), by_condition={k: dict(sorted(v.items())) for k, v in sorted(by_cond.items())}), indent=1))
print("mechanical vs final disagreements:", len(diff)); [print("  ", d) for d in diff]
