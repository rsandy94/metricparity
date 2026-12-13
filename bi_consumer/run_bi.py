"""Deterministic 'dashboard': computes every answerable question's answer from a definition file.

Setups:
  bi_own          catalog SQL; canonical except the alternatives in bi_own.yaml (chosen blind by an independent picker; unchanged by the v2 drift)
  bi_stress       catalog SQL; canonical except the pilot's four deliberate alternatives (archive/bi_own_pilot.yaml): a labelled stress test
  bi_contract_v1  compiled from contract/v1.yaml
  bi_contract_v2  compiled from contract/v2.yaml (used for the drift questions)
Output: bi_consumer/bi_answers.json  {setup: {question_id: answer}}   (answer shapes as in answers.py)
"""
import json, sys, os, yaml
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb
from bi_consumer.answers import run_catalog, run_contract
from catalog.render import load as load_catalog
from compiler.compile import load as load_contract

def main(db="data/tpcds_sf1.duckdb", questions="questions/pilot.jsonl", out="bi_consumer/bi_answers.json"):
    con = duckdb.connect(db, read_only=True)
    cat = load_catalog()
    own = yaml.safe_load(open("bi_consumer/bi_own.yaml"))["alternatives"]
    stress = yaml.safe_load(open("bi_consumer/archive/bi_own_pilot.yaml"))["alternatives"]
    c1, c2 = load_contract("contract/v1.yaml"), load_contract("contract/v2.yaml")
    qs = [json.loads(l) for l in open(questions)]
    res = {"bi_own": {}, "bi_stress": {}, "bi_contract_v1": {}, "bi_contract_v2": {}}
    for r in qs:
        if not r["answerable"]:
            continue
        q = r["query"]
        res["bi_own"][r["id"]] = run_catalog(con, cat, q, own.get(q["metric"]))
        res["bi_stress"][r["id"]] = run_catalog(con, cat, q, stress.get(q["metric"]))
        res["bi_contract_v1"][r["id"]] = run_contract(con, c1, q)
        if r["drift"]:
            res["bi_contract_v2"][r["id"]] = run_contract(con, c2, q)
    json.dump(res, open(out, "w"), indent=1)
    n_diff = sum(1 for r in qs if r["answerable"] and res["bi_own"][r["id"]] != res["bi_contract_v1"][r["id"]])
    n_st = sum(1 for r in qs if r["answerable"] and res["bi_stress"][r["id"]] != res["bi_contract_v1"][r["id"]])
    print(f"wrote {out}; BI-own differs from BI-contract-v1 (exact) on {n_diff} of {len(res['bi_own'])} questions; BI-stress on {n_st}")

if __name__ == "__main__":
    main()
