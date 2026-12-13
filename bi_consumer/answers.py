"""Shared answer shaping. A query spec is:
  {metric, template: single|breakdown|topn|pop, period:{start,end}, dim, top_n, compare:{start,end}|None}
An answer is {"value": float} (single, pop) or {"rows": [{"key": str, "value": float}, ...]}.
pop value = (current / prior - 1) * 100; pop answers also carry "parts": {"current", "prior"} (the metric in each period).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from catalog.render import render
from compiler.compile import compile_metric


def _rows(con, sql):
    return [(str(k), None if v is None else float(v)) for k, v in con.execute(sql).fetchall()]


def _scalar(rows):
    assert len(rows) == 1 and rows[0][0] == "all", rows
    return rows[0][1]


def evaluate(rows_fn, q):
    """rows_fn(start, end, dim, top_n) -> [(k, v)]"""
    t, p = q["template"], q["period"]
    if t == "single":
        return {"value": _scalar(rows_fn(p["start"], p["end"], None, None))}
    if t in ("breakdown", "topn"):
        rows = rows_fn(p["start"], p["end"], q["dim"], q.get("top_n"))
        return {"rows": [{"key": k, "value": v} for k, v in rows]}
    if t == "pop":
        c = q["compare"]
        cur = _scalar(rows_fn(p["start"], p["end"], None, None))
        pri = _scalar(rows_fn(c["start"], c["end"], None, None))
        return {"value": (cur / pri - 1.0) * 100.0, "parts": {"current": cur, "prior": pri}}
    raise ValueError(t)


def run_catalog(con, cat, q, alt_id=None, params=None):
    m = cat[q["metric"]]
    sql = m["canonical"]["sql"] if alt_id is None else next(a for a in m["alternatives"] if a["id"] == alt_id)["sql"]
    return evaluate(lambda s, e, d, n: _rows(con, render(m, sql, s, e, d, n, params)), q)


def run_contract(con, contract, q):
    return evaluate(lambda s, e, d, n: _rows(con, compile_metric(contract, q["metric"], s, e, d, n)), q)


def close(a, b, rel=1e-6):
    """6-significant-figure agreement of two answers of the same shape."""
    def num(x, y):
        if x is None or y is None:
            return x is None and y is None
        return abs(x - y) <= rel * max(abs(x), abs(y), 1e-12)
    if "value" in a:
        return "value" in b and num(a["value"], b["value"])
    if "rows" not in b or len(a["rows"]) != len(b["rows"]):
        return False
    sa = sorted(a["rows"], key=lambda r: r["key"]); sb = sorted(b["rows"], key=lambda r: r["key"])
    return all(x["key"] == y["key"] and num(x["value"], y["value"]) for x, y in zip(sa, sb))
