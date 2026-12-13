"""Deterministic scoring. No LLM judge.

match(answer, expected, tol) / match_q(...)    -> bool   (value or sorted rows, relative tolerance; match_q scores period-over-period on both period values when given)
score_run(run, q, bi_answers, world)           -> dict   (correct@0.1/1/5%, agrees BI-own/BI-contract, attribution, refusal ...)
Worlds: "v1" = canonical v1 definitions (main grid); "v2" = definitions after the drift change (drift test only).
"""
import json, re, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TOLS = (0.001, 0.01, 0.05)

def norm_key(k):
    s = str(k).strip().lower()
    m = re.fullmatch(r"(?:(\d{4})\s*[-_ ]?\s*q([1-4])|q([1-4])\s*[-_ ]?\s*(\d{4}))", s)
    if m:
        y, q = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        return f"{y}-q{q}"
    try:
        f = float(s)
        if f == int(f): return str(int(f))
    except ValueError:
        pass
    return s

def to_shape(a):
    """Normalize an answer dict (expected, BI or model) to ('value', x) | ('rows', {key: v}) | None."""
    if not a: return None
    rows = a.get("rows")
    if rows:
        try:
            d = {norm_key(r["key"]): float(r["value"]) for r in rows}
        except (KeyError, TypeError, ValueError):
            return None
        if len(d) != len(rows): return None
        return ("rows", d)
    if a.get("value") is not None:
        try: return ("value", float(a["value"]))
        except (TypeError, ValueError): return None
    return None

def _close(x, ref, tol):
    return abs(x - ref) <= tol * max(abs(ref), 1e-12)

def match(answer, expected, tol):
    """Does `answer` match `expected` within relative tol? Both are answer dicts. Single-row rows answer is
    accepted for a single-value expectation (and vice versa is not)."""
    a, e = to_shape(answer), to_shape(expected)
    if a is None or e is None: return False
    if e[0] == "value" and a[0] == "rows" and len(a[1]) == 1:
        a = ("value", next(iter(a[1].values())))
    if a[0] != e[0]: return False
    if a[0] == "value": return _close(a[1], e[1], tol)
    return set(a[1]) == set(e[1]) and all(_close(a[1][k], e[1][k], tol) for k in e[1])

POP_ABS_PP_PER_TOL = 200.0   # change tolerance implied by the level tolerance: two levels within tol move a % change by up to ~200*tol points

def _parts(a):
    p = (a or {}).get("parts") or {}
    try: return float(p["current"]), float(p["prior"])
    except (KeyError, TypeError, ValueError): return None

def match_q(answer, expected, tol):
    """Question-level match. Period-over-period (expected carries parts): if the answer gives both period values, it is
    correct when both are within `tol` (relative, same rule as single values) AND the stated change is within
    POP_ABS_PP_PER_TOL*tol percentage points of the expected change. Answers without parts fall back to `match`
    (relative tolerance on the change), so pilot runs 1-3 score exactly as before."""
    ep, ap = _parts(expected), _parts(answer)
    if ep and ap:
        a, e = to_shape(answer), to_shape(expected)
        if not a or not e or a[0] != "value": return False
        return (_close(ap[0], ep[0], tol) and _close(ap[1], ep[1], tol)
                and abs(a[1] - e[1]) <= POP_ABS_PP_PER_TOL * tol)
    return match(answer, expected, tol)

def unit_x100(answer, expected):
    """Diagnostic: right number, wrong scale (fraction vs percent)."""
    a, e = to_shape(answer), to_shape(expected)
    if not a or not e or a[0] != "value" or e[0] != "value": return False
    return any(_close(a[1] * f, e[1], 0.001) for f in (100.0, 0.01)) and not _close(a[1], e[1], 0.001)

def score_run(run, q, bi, world="v1"):
    """run: harness record (final attempt). q: question. bi: bi_answers.json dict."""
    ans = run.get("answer")
    out = dict(run_id=run["run_id"], question_id=q["id"], condition=run["condition"], arm=run["arm"], world=world,
               status=run["status"], harness_failure=run["harness_failure"], template=q["template"], answerable=q["answerable"],
               turn_cap_hit=run["status"] == "turn_cap_hit", no_submission=run["status"] == "no_submission",
               cost_usd=run.get("cost_usd"), wall_s=run.get("wall_s"), num_turns=run.get("num_turns"),
               sql_calls=run.get("sql_calls"), usage=run.get("usage"))
    refused = bool(ans and ans.get("refused"))
    out["refused"] = refused
    if not q["answerable"]:
        out["correct_refusal"] = refused
        out["false_refusal"] = False
        return out
    exp = q["expected"] if world == "v1" else q["drift"]["v2_expected"]
    out["false_refusal"] = refused
    got = (not refused) and to_shape(ans) is not None
    out["answered"] = got
    for t in TOLS:
        out[f"correct_{t}"] = bool(got and match_q(ans, exp, t))
    bi_contract = (bi["bi_contract_v1"] if world == "v1" else bi["bi_contract_v2"])[q["id"]]
    out["agrees_bi_own"] = bool(got and match_q(ans, bi["bi_own"][q["id"]], 0.001))
    out["agrees_bi_contract"] = bool(got and match_q(ans, bi_contract, 0.001))
    if "bi_stress" in bi:   # pilot's deliberate alternatives, kept as a labelled stress-test dashboard (absent in pilot BI files)
        out["agrees_bi_stress"] = bool(got and match_q(ans, bi["bi_stress"][q["id"]], 0.001))
    out["unit_x100"] = bool(got and unit_x100(ans, exp))
    out["wrong"] = bool(got and not out["correct_0.001"])
    if out["wrong"] and world == "v2" and match_q(ans, q["expected"], 0.001):
        out["matched_alts"], out["attribution"] = [], ["stale_v1"]       # drift test: the answer is the old (v1) definition
    elif out["wrong"]:
        hits = [k for k, v in q["alt_values"].items() if match_q(ans, v, 0.001)]
        src = q.get("alt_source") or {}
        pre = [k for k in hits if src.get(k, "pre_registered") == "pre_registered"]
        out["matched_alts"] = hits
        out["attribution"] = hits if hits else ["other"]
        out["attribution_preregistered"] = pre if pre else ["other"]   # pre-registered catalog only (go criterion 4 as briefed)
    return out
