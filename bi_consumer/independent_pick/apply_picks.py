"""Turn the independent picker's letters (picks.yaml) into bi_consumer/bi_own.yaml.

The pilot's bi_own.yaml is archived to bi_consumer/archive/bi_own_pilot.yaml (once). Metrics whose pick is the
canonical definition get no entry (BI-own then equals canonical there). Refuses to run if any pick, the picker's
name or the date is missing. Afterwards: python bi_consumer/run_bi.py
"""
import json, os, shutil, sys
import yaml
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, "bi_consumer")

def main():
    p = yaml.safe_load(open(os.path.join(D, "independent_pick", "picks.yaml")))
    key = json.load(open(os.path.join(D, "independent_pick", ".key.json")))
    missing = [m for m, v in p["picks"].items() if not v.get("letter")]
    if missing or not p.get("picker") or not p.get("date"):
        sys.exit(f"incomplete picks.yaml: picker/date set? missing letters for {missing}")
    alts = {}
    for m, v in p["picks"].items():
        oid = key[m][v["letter"].strip().upper()]
        if oid != "canonical": alts[m] = oid
    arch = os.path.join(D, "archive", "bi_own_pilot.yaml")
    os.makedirs(os.path.dirname(arch), exist_ok=True)
    if not os.path.exists(arch): shutil.copyfile(os.path.join(D, "bi_own.yaml"), arch)
    with open(os.path.join(D, "bi_own.yaml"), "w") as f:
        f.write(f"# BI-own: chosen blind by {p['picker']} on {p['date']} ({p.get('relation_to_author', '')}) via bi_consumer/independent_pick.\n")
        f.write("# Canonical definition for every metric not listed. Pilot version: bi_consumer/archive/bi_own_pilot.yaml\n")
        yaml.safe_dump({"alternatives": alts, "rationale": {m: v.get("why", "") for m, v in p["picks"].items()}}, f, sort_keys=False)
    print(f"wrote bi_own.yaml: {len(alts)} non-canonical picks: {alts}")

if __name__ == "__main__":
    main()
