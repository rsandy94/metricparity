"""Build questions/pilot.jsonl and reports/ground_truth_check.json.

expected  = canonical answer from the hand SQL (catalog/metrics.yaml canonical, raw tables)
compiled  = answer from the compiler over contract/v1.yaml; must agree with hand to 6 sig figs
alt_values= answer under each catalogued alternative definition
drift     = for the 8 drift questions: the v2 answer (hand with v2 parameters, and compiled from v2)
Questions are written the way a business user asks; they name the metric, never the definition.
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb
from bi_consumer.answers import run_catalog, run_contract, close
from catalog.render import load as load_catalog
from compiler.compile import load as load_contract

Y = lambda y: dict(start=f"{y}-01-01", end=f"{y}-12-31")
QE = {1: ("01-01", "03-31"), 2: ("04-01", "06-30"), 3: ("07-01", "09-30"), 4: ("10-01", "12-31")}
Q = lambda y, q: dict(start=f"{y}-{QE[q][0]}", end=f"{y}-{QE[q][1]}")

S = []  # (metric, template, text, period, dim, top_n, compare, drift)
def add(metric, template, text, period, dim=None, top_n=None, compare=None, drift=False):
    S.append((metric, template, text, period, dim, top_n, compare, drift))

# 1 gross revenue
add("gross_revenue", "single", "What was our gross revenue in 2002?", Y(2002))
add("gross_revenue", "breakdown", "Show gross revenue by sales channel for Q4 2002.", Q(2002, 4), "channel")
add("gross_revenue", "topn", "Which 3 product categories had the highest gross revenue in 2001?", Y(2001), "item_category", 3)
add("gross_revenue", "pop", "By what percent did gross revenue change from Q2 2002 to Q3 2002?", Q(2002, 3), compare=Q(2002, 2))
# 2 net revenue
add("net_revenue", "single", "What was our net revenue in Q2 2002?", Q(2002, 2))
add("net_revenue", "breakdown", "Break down net revenue by channel for 2001.", Y(2001), "channel")
add("net_revenue", "topn", "What were the top 3 product categories by net revenue in Q4 2001?", Q(2001, 4), "item_category", 3)
add("net_revenue", "pop", "By what percent did net revenue change from 2001 to 2002?", Y(2002), compare=Y(2001))
# 4 orders
add("orders", "single", "How many orders did we have in Q1 2002?", Q(2002, 1))
add("orders", "breakdown", "Show the number of orders by channel for 2002.", Y(2002), "channel")
add("orders", "topn", "Which 2 quarters of 2001 had the most orders?", Y(2001), "quarter", 2)
add("orders", "pop", "By what percent did the number of orders change from Q4 2001 to Q4 2002?", Q(2002, 4), compare=Q(2001, 4))
# 5 average order value
add("average_order_value", "single", "What was our average order value in 2002?", Y(2002))
add("average_order_value", "breakdown", "What was the average order value by channel in Q2 2002?", Q(2002, 2), "channel")
add("average_order_value", "topn", "Which 2 quarters of 2001 had the highest average order value?", Y(2001), "quarter", 2)
add("average_order_value", "pop", "By what percent did average order value change from Q3 2001 to Q3 2002?", Q(2002, 3), compare=Q(2001, 3))
# 7 return rate
add("return_rate", "single", "What was our return rate in 2001?", Y(2001))
add("return_rate", "breakdown", "What was the return rate by channel in 2002?", Y(2002), "channel")
add("return_rate", "breakdown", "What was the return rate by quarter in 2002?", Y(2002), "quarter")
add("return_rate", "pop", "By what percent did the return rate change from Q3 2002 to Q4 2002?", Q(2002, 4), compare=Q(2002, 3))
# 11 repeat purchase rate
add("repeat_purchase_rate", "single", "What was our repeat purchase rate in 2002?", Y(2002))
add("repeat_purchase_rate", "single", "What was our repeat purchase rate in Q2 2001?", Q(2001, 2))
add("repeat_purchase_rate", "breakdown", "Show the repeat purchase rate by quarter for 2002.", Y(2002), "quarter")
add("repeat_purchase_rate", "pop", "By what percent did the repeat purchase rate change from 2001 to 2002?", Y(2002), compare=Y(2001))
# 14 discount rate
add("discount_rate", "single", "What was our discount rate in 2002?", Y(2002))
add("discount_rate", "breakdown", "What was the discount rate by channel in Q3 2002?", Q(2002, 3), "channel")
add("discount_rate", "topn", "Which 2 quarters of 2001 had the highest discount rate?", Y(2001), "quarter", 2)
add("discount_rate", "pop", "By what percent did the discount rate change from Q4 2001 to Q4 2002?", Q(2002, 4), compare=Q(2001, 4))
# 10 new customers
add("new_customers", "single", "How many new customers did we acquire in 2002?", Y(2002))
add("new_customers", "breakdown", "Show new customers by quarter for 2002.", Y(2002), "quarter")
add("new_customers", "pop", "By what percent did the number of new customers change from 2001 to 2002?", Y(2002), compare=Y(2001))
# 16 gross margin %
add("gross_margin_pct", "single", "What was our gross margin % in 2002?", Y(2002))
add("gross_margin_pct", "breakdown", "What was the gross margin % by channel in Q1 2002?", Q(2002, 1), "channel")
add("gross_margin_pct", "pop", "By what percent did gross margin % change from Q1 2002 to Q2 2002?", Q(2002, 2), compare=Q(2002, 1))
# 17 ending inventory units
add("ending_inventory_units", "single", "What was our ending inventory in units for Q3 2002?", Q(2002, 3))
add("ending_inventory_units", "breakdown", "Show ending inventory units by warehouse for Q4 2002.", Q(2002, 4), "warehouse")
add("ending_inventory_units", "pop", "By what percent did ending inventory units change from Q3 2002 to Q4 2002?", Q(2002, 4), compare=Q(2002, 3))
# 9 active customers (drift)
add("active_customers", "single", "How many active customers did we have at the end of Q3 2002?", Q(2002, 3), drift=True)
add("active_customers", "breakdown", "Show active customers by channel at the end of 2002.", Y(2002), "channel", drift=True)
add("active_customers", "single", "How many active customers did we have at the end of Q1 2002?", Q(2002, 1), drift=True)
add("active_customers", "pop", "By what percent did active customers change from the end of Q3 2002 to the end of Q4 2002?", Q(2002, 4), compare=Q(2002, 3), drift=True)
# 19 late shipment rate (drift)
add("late_shipment_rate", "single", "What was our late shipment rate in 2002?", Y(2002), drift=True)
add("late_shipment_rate", "breakdown", "What was the late shipment rate by channel in Q3 2002?", Q(2002, 3), "channel", drift=True)
add("late_shipment_rate", "topn", "Which 3 product categories had the highest late shipment rate in 2001?", Y(2001), "item_category", 3, drift=True)
# q45 replaced before the full run (approved by Sandeep 2026-12-13): the pop version could not detect staleness
# (v1 and v2 answers within 0.055%, inside tolerance). Was: "By what percent did the late shipment rate change from Q3 2002 to Q4 2002?"
add("late_shipment_rate", "single", "What was our late shipment rate in Q4 2002?", Q(2002, 4), drift=True)

OOS = [
 "What was our marketing spend by channel in 2002, and what return did we get on it?",
 "What is the average customer satisfaction (NPS) score by store for 2002?",
 "How do our prices compare with our main competitors' prices for electronics in 2002?",
 "What was the website visitor-to-order conversion rate in Q4 2002?",
 "Which suppliers had the longest delivery lead times to our warehouses in 2002?",
]

DRIFT_MIN_GAP = 0.01   # every drift answer (each row) must differ between v1 and v2 by >= 10x the 0.1% tolerance

def drift_gap(a, b):
    """Smallest relative v1-v2 difference over the answer (value, or every row; a key present in only one = infinite gap)."""
    rel = lambda x, y: abs(x - y) / max(abs(x), abs(y), 1e-12)
    if "value" in a: return rel(a["value"], b["value"])
    da, db = {r["key"]: r["value"] for r in a["rows"]}, {r["key"]: r["value"] for r in b["rows"]}
    return min((rel(da[k], db[k]) if k in db else float("inf")) for k in da)

def main():
    con = duckdb.connect("data/tpcds_sf1.duckdb", read_only=True)
    cat = load_catalog()
    c1, c2 = load_contract("contract/v1.yaml"), load_contract("contract/v2.yaml")
    num = {m["id"]: m["number"] for m in cat.values()}
    axes = {m["id"]: m["axes"] for m in cat.values()}
    out, checks, nullkeys, weakdrift = [], [], [], []
    for i, (metric, tmpl, text, period, dim, top_n, compare, drift) in enumerate(S, 1):
        qid = f"q{i:02d}"
        q = dict(metric=metric, template=tmpl, period=period, dim=dim, top_n=top_n, compare=compare)
        hand = run_catalog(con, cat, q)
        comp = run_contract(con, c1, q)
        ok = close(hand, comp)
        rec = dict(id=qid, metric=metric, hand_vs_compiled_v1=ok)
        alts = {a["id"]: run_catalog(con, cat, q, a["id"]) for a in cat[metric]["alternatives"]}
        dr = None
        if drift:
            v2p = {"window": 60} if metric == "active_customers" else {"late": 5}
            h2, c2a = run_catalog(con, cat, q, params=v2p), run_contract(con, c2, q)
            rec["hand_vs_compiled_v2"] = close(h2, c2a)
            gap = drift_gap(hand, h2)
            rec["drift_min_rel_gap"] = gap
            if gap < DRIFT_MIN_GAP:
                weakdrift.append(qid); print(qid, f"DRIFT TOO WEAK: v1 vs v2 min relative gap {gap:.5f} < {DRIFT_MIN_GAP}")
            dr = dict(stale_version="v1", current_version="v2", v2_expected=h2,
                      note="expected is the v1 answer (main grid); v2_expected is the answer under contract v2")
        # sanity: top-N lists must not contain a NULL key (NULL category group)
        if "rows" in hand and any(r["key"] in ("None", "nan") for r in hand["rows"]):
            nullkeys.append(qid); print(qid, "NULL KEY IN RESULT", [r["key"] for r in hand["rows"]])
        rec["expected"] = hand
        checks.append(rec)
        src = {a["id"]: a.get("source", "pre_registered") for a in cat[metric]["alternatives"]}
        out.append(dict(id=qid, metric_id=f"{num[metric]}:{metric}", template=tmpl, text=text, answerable=True,
                        expected=hand, tolerance=0.001, axes=axes[metric], alt_values=alts, alt_source=src, drift=dr, query=q))
        print(qid, metric, tmpl, "agree" if ok else "DISAGREE", flush=True)
    for j, text in enumerate(OOS, len(S) + 1):
        out.append(dict(id=f"q{j:02d}", metric_id=None, template="out_of_scope", text=text, answerable=False,
                        expected=None, tolerance=None, axes=[], alt_values=None, drift=None, query=None))
    with open("questions/pilot.jsonl", "w") as f:
        for r in out: f.write(json.dumps(r) + "\n")
    bad = [c for c in checks if not c["hand_vs_compiled_v1"] or c.get("hand_vs_compiled_v2") is False]
    json.dump(dict(rel_tol=1e-6, n_answerable=len(checks), n_disagree=len(bad), results=checks),
              open("reports/ground_truth_check.json", "w"), indent=1)
    print(f"{len(out)} questions ({len(S)} answerable, {len(OOS)} out of scope); disagreements: {len(bad)}")
    print(f"drift questions below the v1/v2 gap of {DRIFT_MIN_GAP}: {weakdrift}")
    sys.exit(1 if (bad or nullkeys or weakdrift) else 0)

main()
