"""Post-hoc diagnostic (does NOT change any pilot score or the data).

TPC-DS date_dim.d_qoy / d_quarter_name are wrong on the first day of each quarter. For every wrong main-grid answer,
recompute the question the way an analyst who trusts d_qoy would (quarter periods = the dates that carry that d_qoy;
quarter labels = d_year-Qd_qoy), for the canonical definition and for every catalogued alternative, and test whether the wrong answer
matches within 0.1%. Output: reports/posthoc_qoy.json
"""
import json, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb
from bi_consumer.answers import run_catalog
from catalog.render import load as load_catalog
from scoring.score import match, to_shape


def _decimals(x):
    t = repr(float(x))
    if "e" in t: return 0
    d = t.split(".")[1].rstrip("0") if "." in t else ""
    return len(d)


def match_round(answer, ref):
    """Like match(), but each number may also differ from the reference by half a unit in its own last printed decimal
    (the model rounded). Used only as a diagnostic, never for the primary score."""
    a, e = to_shape(answer), to_shape(ref)
    if a is None or e is None: return False
    if e[0] == "value" and a[0] == "rows" and len(a[1]) == 1: a = ("value", next(iter(a[1].values())))
    if a[0] != e[0]: return False
    ok = lambda x, r: abs(x - r) <= max(0.001 * abs(r), 0.5 * 10 ** -_decimals(x) + 1e-12)
    if a[0] == "value": return ok(a[1], e[1])
    return set(a[1]) == set(e[1]) and all(ok(a[1][k], e[1][k]) for k in e[1])

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
con = duckdb.connect(f"{R}/data/tpcds_sf1.duckdb", read_only=True)
cat = load_catalog()
QTR_L = "CAST(year(d.d_date) AS VARCHAR) || '-Q' || CAST(quarter(d.d_date) AS VARCHAR) AS qtr"
QTR_R = "CAST(year(rd.d_date) AS VARCHAR) || '-Q' || CAST(quarter(rd.d_date) AS VARCHAR) AS rqtr"
KF = "CAST(year(f) AS VARCHAR) || '-Q' || CAST(quarter(f) AS VARCHAR)"
QOY_L = "CAST(d.d_year AS VARCHAR) || '-Q' || CAST(d.d_qoy AS VARCHAR) AS qtr"
QOY_R = "CAST(rd.d_year AS VARCHAR) || '-Q' || CAST(rd.d_qoy AS VARCHAR) AS rqtr"
# quarter of a first-purchase date under d_qoy: join-free, checked against date_dim below
QOY_KF = "(SELECT CAST(d_year AS VARCHAR) || '-Q' || CAST(d_qoy AS VARCHAR) FROM date_dim WHERE d_date = f)"

def qoy_period(p):
    """If p is exactly a calendar quarter, return the date span that carries that d_qoy; else p unchanged."""
    s, e = dt.date.fromisoformat(p["start"]), dt.date.fromisoformat(p["end"])
    if s.day == 1 and s.month in (1, 4, 7, 10) and (e + dt.timedelta(days=1)).day == 1 and (e + dt.timedelta(days=1)).month == (s.month + 2) % 12 + 1:
        y, k = s.year, (s.month - 1) // 3 + 1
        lo, hi = con.execute("select min(d_date), max(d_date) from date_dim where d_year=? and d_qoy=?", [y, k]).fetchone()
        return dict(start=str(lo), end=str(hi))
    return p

def shadow_answer(q, alt_id=None):
    sq = dict(q); sq["period"] = qoy_period(q["period"]); sq["compare"] = qoy_period(q["compare"]) if q.get("compare") else None
    m = cat[q["metric"]]
    sql = m["canonical"]["sql"] if alt_id is None else next(a for a in m["alternatives"] if a["id"] == alt_id)["sql"]
    sql = sql.replace(QTR_L, QOY_L).replace(QTR_R, QOY_R)
    m2 = dict(m); m2["dims"] = {k: dict(v, KF=(QOY_KF if v.get("KF") == KF else v.get("KF"))) for k, v in m["dims"].items()}
    from bi_consumer.answers import evaluate, _rows
    from catalog.render import render
    return evaluate(lambda s, e, d, n: _rows(con, render(m2, sql, s, e, d, n)), sq)

def main():
    qs = {q["id"]: q for q in map(json.loads, open(f"{R}/questions/pilot.jsonl"))}
    runs = {r["run_id"]: r for r in map(json.loads, open(f"{R}/runs/runs.jsonl"))}
    scored = [json.loads(l) for l in open(f"{R}/runs/scored.jsonl")]
    # sanity: the join-free assumption for first-purchase dates
    cache, out = {}, []
    for s in scored:
        if s["arm"] != "main" or not s.get("wrong"): continue
        q = qs[s["question_id"]]
        if q["question_id" if False else "id"] not in cache:
            qq = q["query"]
            cache[q["id"]] = {"canonical": shadow_answer(qq), **{a["id"]: shadow_answer(qq, a["id"]) for a in cat[qq["metric"]]["alternatives"]}}
        ans = runs[s["run_id"]]["answer"]
        sh = cache[q["id"]]
        hits = [k for k, v in sh.items() if match(ans, v, 0.001)]
        # does the quarter shift change the truth at all?
        changed = not match(q["expected"], sh["canonical"], 0.001)
        refs = {"expected": q["expected"], **{"alt:" + k: v for k, v in q["alt_values"].items()}, **{"qoy:" + k: v for k, v in sh.items()}}
        rhits = [k for k, v in refs.items() if match_round(ans, v)]
        if s["attribution"] != ["other"]: category = "1_matches_catalogued_alt_exact"
        elif hits: category = "2_matches_d_qoy_bucketed_reference_exact"
        elif rhits: category = "3_matches_a_reference_only_after_allowing_rounding"
        else: category = "4_unexplained_by_mechanical_tests"
        out.append(dict(run_id=s["run_id"], question_id=q["id"], condition=s["condition"], shadow_changes_expected=changed,
                        qoy_shadow_matches=hits, rounding_aware_matches=rhits, category=category, prior_attribution=s["attribution"]))
    explained = [o for o in out if o["qoy_shadow_matches"]]
    import collections
    summary = dict(wrong_answers=len(out), categories=dict(collections.Counter(o["category"] for o in out)),
                   qoy_exact_matches_total=len(explained),
                   questions_where_shift_changes_expected=sorted({o["question_id"] for o in out if o["shadow_changes_expected"]}))
    json.dump(dict(summary=summary, runs=out), open(f"{R}/reports/posthoc_qoy.json", "w"), indent=1)
    print(json.dumps(summary, indent=1))
    for o in out:
        if o["category"].startswith("4"): print("UNEXPLAINED", o["run_id"])
        if o["category"].startswith("3"): print("ROUNDING", o["run_id"], o["rounding_aware_matches"][:3])

main()
