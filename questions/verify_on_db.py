"""Check that stored ground truth (expected, alt_values, drift v2) is reproduced on another database copy.
Usage: python questions/verify_on_db.py <db>   Exits non-zero on any difference (6 significant figures)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb
from bi_consumer.answers import run_catalog, run_contract, close
from catalog.render import load as load_catalog
from compiler.compile import load as load_contract
con = duckdb.connect(sys.argv[1], read_only=True); cat = load_catalog()
c1, c2 = load_contract("contract/v1.yaml"), load_contract("contract/v2.yaml")
bad = []
n = 0
for q in map(json.loads, open("questions/pilot.jsonl")):
    if not q["answerable"]: continue
    qq = q["query"]; n += 1
    checks = {"expected_hand": (run_catalog(con, cat, qq), q["expected"]), "expected_compiled": (run_contract(con, c1, qq), q["expected"])}
    for k, v in q["alt_values"].items(): checks["alt:" + k] = (run_catalog(con, cat, qq, k), v)
    if q["drift"]:
        v2p = {"window": 60} if qq["metric"] == "active_customers" else {"late": 5}
        checks["v2_hand"] = (run_catalog(con, cat, qq, params=v2p), q["drift"]["v2_expected"])
        checks["v2_compiled"] = (run_contract(con, c2, qq), q["drift"]["v2_expected"])
    bad += [(q["id"], k) for k, (a, b) in checks.items() if not close(a, b)]
print(f"{n} answerable questions re-computed on {sys.argv[1]}; differences from stored ground truth: {len(bad)}", bad[:10])
sys.exit(1 if bad else 0)
