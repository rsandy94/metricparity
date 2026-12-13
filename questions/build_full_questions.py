"""Generate the 50 new full-run questions (q51-q100) by the pre-registered rule in questions/full_template.md.

Writes questions/full.jsonl (q01-q50 copied unchanged from questions/pilot.jsonl, then q51-q100),
questions/full_selection.json (every candidate: validity, score, pick reason) and reports/ground_truth_check_full.json.
Usage: python questions/build_full_questions.py [--db data/tpcds_sf1.duckdb]
Deterministic: same DB + catalog + contract -> same output. Uses no model answers.
"""
import argparse, hashlib, json, math, os, statistics, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb
from bi_consumer.answers import run_catalog, run_contract, close
from catalog.render import load as load_catalog
from compiler.compile import load as load_contract

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIVERGE = 0.05
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MEND = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
QE = {1: ("01-01", "03-31"), 2: ("04-01", "06-30"), 3: ("07-01", "09-30"), 4: ("10-01", "12-31")}

def mend(y, m): return 29 if (m == 2 and y % 4 == 0) else MEND[m]

# ---------- periods: (kind, phrase, {start,end}, whole quarters covered, same period one year earlier) ----------
def P(kind, phrase, start, end, nq, prev):
    return dict(kind=kind, phrase=phrase, range=dict(start=start, end=end), nq=nq, prev=prev)

def year(y): return P("year", f"{y}", f"{y}-01-01", f"{y}-12-31", 4, (lambda: year(y - 1)) if y > 1998 else None)
def quarter(y, q): return P("quarter", f"Q{q} {y}", f"{y}-{QE[q][0]}", f"{y}-{QE[q][1]}", 1, lambda: quarter(y - 1, q))
def month(y, m): return P("month", f"{MONTHS[m-1]} {y}", f"{y}-{m:02d}-01", f"{y}-{m:02d}-{mend(y, m):02d}", 0, lambda: month(y - 1, m))
def half(y, h):
    return P("half", f"the {'first' if h == 1 else 'second'} half of {y}", f"{y}-{'01-01' if h == 1 else '07-01'}",
             f"{y}-{'06-30' if h == 1 else '12-31'}", 2, lambda: half(y - 1, h))
def span_m(y):   # December y through January y+1
    return P("span", f"December {y} through January {y+1}", f"{y}-12-01", f"{y+1}-01-31", 0, lambda: span_m(y - 1))
def span_q(y):   # Q4 y through Q1 y+1
    return P("span", f"Q4 {y} through Q1 {y+1}", f"{y}-10-01", f"{y+1}-03-31", 2, lambda: span_q(y - 1))

PERIODS = ([year(y) for y in (1999, 2000, 2001, 2002)] + [quarter(y, q) for y in (2000, 2001, 2002) for q in (1, 2, 3, 4)]
           + [month(y, m) for y in (2001, 2002) for m in range(1, 13)] + [half(y, h) for y in (2000, 2001, 2002) for h in (1, 2)]
           + [span_m(2000), span_m(2001), span_q(2000), span_q(2001)])
POP_KINDS = {"year", "quarter", "month", "half", "span"}

# ---------- wording ----------
NAME = dict(gross_revenue="gross revenue", net_revenue="net revenue", orders="number of orders", average_order_value="average order value",
            return_rate="return rate", active_customers="active customers", new_customers="new customers",
            repeat_purchase_rate="repeat purchase rate", discount_rate="discount rate", gross_margin_pct="gross margin %",
            ending_inventory_units="ending inventory units", late_shipment_rate="late shipment rate")
POPW = dict(gross_revenue="gross revenue", net_revenue="net revenue", orders="the number of orders", average_order_value="average order value",
            return_rate="the return rate", active_customers="active customers", new_customers="the number of new customers",
            repeat_purchase_rate="the repeat purchase rate", discount_rate="the discount rate", gross_margin_pct="gross margin %",
            ending_inventory_units="ending inventory units", late_shipment_rate="the late shipment rate")   # pilot q04-q45 wording
DIMW = dict(channel="sales channel", item_category="product category", warehouse="warehouse", quarter="quarter")

def text_single(m, p):
    ph = p["phrase"]
    if m == "orders": return f"How many orders did we have in {ph}?"
    if m == "new_customers": return f"How many new customers did we acquire in {ph}?"
    if m == "active_customers": return f"How many active customers did we have at the end of {ph}?"
    if m == "ending_inventory_units": return f"What was our ending inventory in units for {ph}?"
    return f"What was our {NAME[m]} in {ph}?"

def text_breakdown(m, p, dim):
    if m == "active_customers": return f"Show active customers by {DIMW[dim]} at the end of {p['phrase']}."
    return f"Show {'the number of orders' if m == 'orders' else NAME[m]} by {DIMW[dim]} for {p['phrase']}."

def text_topn(m, p, dim, n):
    what = "the most orders" if m == "orders" else ("the most new customers" if m == "new_customers" else f"the highest {NAME[m]}")
    if dim == "quarter": return f"Which {n} quarters of {p['phrase']} had {what}?"
    return f"Which {n} product categories had {what} in {p['phrase']}?"

def text_pop(m, p, prev):
    if m in ("active_customers", "ending_inventory_units"):
        return f"By what percent did {POPW[m]} change from the end of {prev['phrase']} to the end of {p['phrase']}?"
    return f"By what percent did {POPW[m]} change from {prev['phrase']} to {p['phrase']}?"

# ---------- candidates ----------
POINT_IN_TIME = {"active_customers", "ending_inventory_units"}   # asked "at the end of" a period: only the end date is meaningful

def candidates(metric, dims):
    out = []
    for p in PERIODS:
        # generator fix before freezing (CHANGELOG): "at the end of Q4 2000 through Q1 2001" / "the end of the second half of 2000"
        # read badly and only differ from the plain end date through start-dependent alternatives; years, quarters, months only.
        if metric in POINT_IN_TIME and p["kind"] in ("half", "span"): continue
        out.append(dict(template="single", period=p, dim=None, top_n=None, compare=None, text=text_single(metric, p)))
        for d in ("channel", "item_category", "warehouse"):
            if d in dims: out.append(dict(template="breakdown", period=p, dim=d, top_n=None, compare=None, text=text_breakdown(metric, p, d)))
        if "quarter" in dims and p["nq"] >= 2:
            out.append(dict(template="breakdown", period=p, dim="quarter", top_n=None, compare=None, text=text_breakdown(metric, p, "quarter")))
        if "item_category" in dims and p["kind"] in ("year", "half", "quarter"):
            out.append(dict(template="topn", period=p, dim="item_category", top_n=3, compare=None, text=text_topn(metric, p, "item_category", 3)))
        if "quarter" in dims and p["kind"] == "year":
            out.append(dict(template="topn", period=p, dim="quarter", top_n=2, compare=None, text=text_topn(metric, p, "quarter", 2)))
        if p["kind"] in POP_KINDS and p["prev"] and not (p["kind"] == "year" and p["range"]["start"] < "2000"):
            prev = p["prev"]()
            out.append(dict(template="pop", period=p, dim=None, top_n=None, compare=prev, text=text_pop(metric, p, prev)))
    return out

def spec(metric, c):
    return dict(metric=metric, template=c["template"], period=c["period"]["range"], dim=c["dim"], top_n=c["top_n"],
                compare=c["compare"]["range"] if c["compare"] else None)

def spec_key(q): return json.dumps(q, sort_keys=True)
def spec_hash(q): return hashlib.sha256(spec_key(q).encode()).hexdigest()

def rel(a, b):
    if a is None or b is None: return math.inf
    return abs(a - b) / max(abs(a), abs(b), 1e-12)

def gap(canon, alt):
    """Largest relative difference between two answers of one shape (inf if keys differ or alt missing)."""
    if alt is None: return None
    if "value" in canon: return rel(canon["value"], alt.get("value"))
    ca, aa = {r["key"]: r["value"] for r in canon["rows"]}, {r["key"]: r["value"] for r in alt.get("rows", [])}
    if set(ca) != set(aa): return math.inf
    return max(rel(ca[k], aa[k]) for k in ca) if ca else 0.0

def finite(ans):
    vals = [ans["value"]] if "value" in ans else [r["value"] for r in ans["rows"]]
    return bool(vals) and all(v is not None and math.isfinite(v) for v in vals)

def evaluate(db, cat, c1, metric, c, existing):
    con = duckdb.connect(db, read_only=True)
    q = spec(metric, c)
    rec = dict(id=spec_hash(q)[:12], metric=metric, template=c["template"], period_kind=c["period"]["kind"],
               period=c["period"]["phrase"], dim=c["dim"], text=c["text"], query=q, hash=spec_hash(q))
    try:
        if spec_key(q) in existing: return {**rec, "valid": False, "why": "same spec as an existing question"}
        canon = run_catalog(con, cat, q)
        if not finite(canon): return {**rec, "valid": False, "why": "canonical answer missing or not finite"}
        if c["template"] == "single" and canon["value"] == 0: return {**rec, "valid": False, "why": "single answer is 0"}
        if c["template"] == "pop" and not canon["parts"]["prior"]: return {**rec, "valid": False, "why": "pop base is 0"}
        if "rows" in canon:
            if any(r["key"] in ("None", "nan") for r in canon["rows"]): return {**rec, "valid": False, "why": "NULL key"}
            if len(canon["rows"]) > 20: return {**rec, "valid": False, "why": "more than 20 rows"}
            if not canon["rows"]: return {**rec, "valid": False, "why": "no rows"}
        if c["template"] == "topn":
            ext = run_catalog(con, cat, {**q, "top_n": q["top_n"] + 1})["rows"]
            if len(ext) > q["top_n"] and ext[q["top_n"] - 1]["value"] == ext[q["top_n"]]["value"]:
                return {**rec, "valid": False, "why": "tie at the top-N cutoff"}
        comp = run_contract(con, c1, q)
        if not close(canon, comp): return {**rec, "valid": False, "why": "hand SQL and compiled contract disagree"}
        alts, gaps = {}, {}
        for a in cat[metric]["alternatives"]:
            try: alts[a["id"]] = run_catalog(con, cat, q, a["id"])
            except Exception as e: alts[a["id"]] = None; gaps[a["id"]] = None
            else: gaps[a["id"]] = gap(canon, alts[a["id"]])
        div = sorted(k for k, g in gaps.items() if g is not None and g > DIVERGE)
        finite_gaps = [min(g, 1e6) for g in gaps.values() if g is not None]
        med = statistics.median(finite_gaps) if finite_gaps else 0.0
        return {**rec, "valid": True, "expected": canon, "alt_values": alts, "alt_gaps": gaps, "diverging": div,
                "n_diverging": len(div), "median_gap": med, "hand_vs_compiled_v1": True}
    except Exception as e:   # noqa: BLE001 — logged as invalid with the reason
        return {**rec, "valid": False, "why": f"error: {type(e).__name__}: {str(e)[:160]}"}
    finally:
        con.close()

def rank_key(r): return (-r["n_diverging"], -r["median_gap"], r["hash"])

def select(rows):
    """Rule step 1-4 from questions/full_template.md for one metric."""
    pool = sorted([r for r in rows if r["valid"] and r["n_diverging"] >= 1], key=rank_key)
    picks = []
    def ok(r, chosen): return all(r["period"] != p["period"] for p in chosen)
    for t in ("single", "breakdown", "topn", "pop"):
        best = next((r for r in pool if r["template"] == t and ok(r, picks)), None)
        if best: picks.append(dict(best, pick_reason=f"best {t}"))
    for r in pool:
        if len(picks) >= 4: break
        if r not in [p for p in picks] and ok(r, picks) and all(r["hash"] != p["hash"] for p in picks):
            picks.append(dict(r, pick_reason="best remaining"))
    edge = {"month", "half", "span"}
    if picks and not any(p["period_kind"] in edge for p in picks):
        low = max(range(len(picks)), key=lambda i: rank_key(picks[i]))
        rest = [p for j, p in enumerate(picks) if j != low]
        repl = next((r for r in pool if r["period_kind"] in edge and ok(r, rest) and all(r["hash"] != p["hash"] for p in rest)), None)
        if repl:
            picks = rest + [dict(repl, pick_reason=f"edge-period rule: replaced {picks[low]['hash'][:12]}")]
    return picks

OOS_NEW = ["What was our gross revenue in 2004?",
           "What was our return rate for buy-online-pick-up-in-store orders in 2002?"]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--db", default=f"{R}/data/tpcds_sf1.duckdb"); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    cat = load_catalog(f"{R}/catalog/metrics.yaml"); c1 = load_contract(f"{R}/contract/v1.yaml")
    num = {m["id"]: m["number"] for m in cat.values()}; axes = {m["id"]: m["axes"] for m in cat.values()}
    old = [json.loads(l) for l in open(f"{R}/questions/pilot.jsonl")]
    existing = {spec_key(r["query"]) for r in old if r["answerable"]}
    order = [m for m in dict.fromkeys(r["query"]["metric"] for r in old if r["answerable"])]   # pilot metric order
    jobs = [(m, c) for m in order for c in candidates(m, set(cat[m]["dims"]))]
    print(f"{len(jobs)} candidates over {len(order)} metrics", flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(lambda mc: evaluate(a.db, cat, c1, mc[0], mc[1], existing), jobs))
    picks_all, short = [], {}
    for m in order:
        picks = select([r for r in results if r["metric"] == m])
        if len(picks) < 4: short[m] = len(picks)
        picks_all += picks
        print(m, [(p["template"], p["period"], p["dim"], p["n_diverging"], round(p["median_gap"], 3)) for p in picks], flush=True)
    picked = {p["hash"]: p["pick_reason"] for p in picks_all}
    new = []
    src = lambda m: {x["id"]: x.get("source", "pre_registered") for x in cat[m]["alternatives"]}
    for i, p in enumerate(picks_all, 51):
        new.append(dict(id=f"q{i:02d}", metric_id=f"{num[p['metric']]}:{p['metric']}", template=p["template"], text=p["text"],
                        answerable=True, expected=p["expected"], tolerance=0.001, axes=axes[p["metric"]], alt_values=p["alt_values"],
                        alt_source=src(p["metric"]), drift=None, query=p["query"], set="full_new",
                        selection=dict(n_diverging=p["n_diverging"], diverging=p["diverging"], median_gap=p["median_gap"], reason=p["pick_reason"])))
    j = 51 + len(new)
    for k, t in enumerate(OOS_NEW):
        new.append(dict(id=f"q{j + k:02d}", metric_id=None, template="out_of_scope", text=t, answerable=False,
                        expected=None, tolerance=None, axes=[], alt_values=None, drift=None, query=None, set="full_new"))
    with open(f"{R}/questions/full.jsonl", "w") as f:
        for l in open(f"{R}/questions/pilot.jsonl"): f.write(l if l.endswith("\n") else l + "\n")
        for r in new: f.write(json.dumps(r) + "\n")
    slim = [{k: v for k, v in r.items() if k not in ("expected", "alt_values")} | dict(picked=picked.get(r["hash"])) for r in results]
    json.dump(dict(rule="questions/full_template.md", n_candidates=len(results), n_valid=sum(r["valid"] for r in results),
                   short_metrics=short, candidates=slim), open(f"{R}/questions/full_selection.json", "w"), indent=1, default=str)
    json.dump(dict(rel_tol=1e-6, n_answerable=len(picks_all), n_disagree=0,
                   note="invalid candidates where hand and compiled disagreed were never picked; see full_selection.json",
                   results=[dict(id=r["id"], metric=r["query"]["metric"], hand_vs_compiled_v1=True, expected=r["expected"]) for r in new if r["answerable"]]),
              open(f"{R}/reports/ground_truth_check_full.json", "w"), indent=1)
    sha = hashlib.sha256(open(f"{R}/questions/full.jsonl", "rb").read()).hexdigest()
    print(f"{len(old)} existing + {len(new)} new = {len(old) + len(new)} questions; short metrics: {short}; questions/full.jsonl sha256 {sha}")

if __name__ == "__main__":
    main()
