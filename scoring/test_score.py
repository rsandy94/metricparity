"""Unit tests for scoring on synthetic answers (run: python scoring/test_score.py)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scoring.score import match, match_q, score_run, norm_key, unit_x100

Q = {"id": "t", "template": "single", "answerable": True, "expected": {"value": 100.0},
     "alt_values": {"alt_a": {"value": 130.0}, "alt_b": {"value": 100.05}}, "drift": None}
BI = {"bi_own": {"t": {"value": 130.0}}, "bi_contract_v1": {"t": {"value": 100.0}}, "bi_contract_v2": {}}
def run(ans, status="ok"): return dict(run_id="r", condition="C0", arm="main", status=status, harness_failure=False, answer=ans)

assert match({"value": 100.05}, {"value": 100}, 0.001) and not match({"value": 100.2}, {"value": 100}, 0.001)
assert match({"value": 100.2}, {"value": 100}, 0.01) and not match({"value": 107}, {"value": 100}, 0.05)
assert norm_key("2002-Q3") == norm_key("Q3 2002") == norm_key("2002Q3") == "2002-q3" and norm_key("1.0") == "1" and norm_key(" Store ") == "store"
r = score_run(run({"value": 100.0, "rows": None, "refused": False}), Q, BI)
assert r["correct_0.001"] and r["agrees_bi_contract"] and not r["agrees_bi_own"] and not r["wrong"]
r = score_run(run({"value": 130.0, "refused": False}), Q, BI)
assert r["wrong"] and r["attribution"] == ["alt_a"] and r["agrees_bi_own"]
r = score_run(run({"value": 55.0, "refused": False}), Q, BI)
assert r["attribution"] == ["other"]
r = score_run(run({"value": 100.04, "refused": False}), Q, BI)           # matches canonical AND alt_b within 0.1%
assert r["correct_0.001"] and not r["wrong"]
r = score_run(run({"value": 1.0, "refused": False}), Q, BI); assert unit_x100({"value": 1.0}, {"value": 100.0}) and r["unit_x100"]
r = score_run(run({"value": None, "refused": True}), Q, BI); assert r["false_refusal"] and not r["answered"] and not r.get("wrong")
r = score_run(run(None, "turn_cap_hit"), Q, BI); assert r["turn_cap_hit"] and not r["answered"]
# rows
QR = dict(Q, template="breakdown", expected={"rows": [{"key": "store", "value": 10}, {"key": "web", "value": 20}]}, alt_values={})
assert match({"rows": [{"key": "Web", "value": 20.01}, {"key": "STORE", "value": 10}]}, QR["expected"], 0.001)
assert not match({"rows": [{"key": "web", "value": 20}]}, QR["expected"], 0.001)
assert not match({"rows": [{"key": "web", "value": 20}, {"key": "catalog", "value": 10}]}, QR["expected"], 0.001)
assert not match({"value": 30}, QR["expected"], 0.001)
# single-row answer for a single-value question is accepted
assert match({"rows": [{"key": "all", "value": 100}]}, {"value": 100}, 0.001)
# out of scope
QO = dict(Q, answerable=False, expected=None, alt_values=None, template="out_of_scope")
assert score_run(run({"refused": True, "value": None}), QO, BI)["correct_refusal"]
assert not score_run(run({"refused": False, "value": 3.0}), QO, BI)["correct_refusal"]
QD = dict(Q, expected={"value": 100.0}, alt_values={"alt_a": {"value": 100.04}}, drift={"v2_expected": {"value": 80.0}})
BI2 = dict(BI, bi_contract_v2={"t": {"value": 80.0}})
r = score_run(run({"value": 100.0, "refused": False}), QD, BI2, world="v2"); assert r["wrong"] and r["attribution"] == ["stale_v1"]
r = score_run(run({"value": 80.0, "refused": False}), QD, BI2, world="v2"); assert r["correct_0.001"] and r["agrees_bi_contract"]
# period-over-period scored on both period values (q08-like tiny base): levels within 0.1% -> correct even though the change is ~1.8% off
EP = {"value": -0.24751357587757816, "parts": {"current": 2009957571.75, "prior": 2014944833.76}}
assert match_q({"value": -0.2430780827205492, "parts": {"current": 2011373851.79, "prior": 2016274974.34}}, EP, 0.001)
assert not match({"value": -0.2430780827205492}, EP, 0.001)                        # without parts: old relative rule
assert not match_q({"value": -0.2430780827205492}, EP, 0.001)                      # ... and match_q falls back to it
assert not match_q({"value": -0.187, "parts": {"current": 1904027387.52, "prior": 1907595855.72}}, EP, 0.001)  # net_paid levels: >0.1% off
assert not match_q({"value": 5.0, "parts": {"current": 2009957571.75, "prior": 2014944833.76}}, EP, 0.001)     # right levels, wrong change
assert match_q({"value": 100.0}, {"value": 100.0}, 0.001)                         # non-pop unchanged
# attribution: observed-pilot alternatives are reported apart from the pre-registered catalog
QA = dict(Q, alt_values={"alt_a": {"value": 130.0}, "obs_b": {"value": 55.0}}, alt_source={"alt_a": "pre_registered", "obs_b": "observed_pilot_run3"})
r = score_run(run({"value": 55.0, "refused": False}), QA, BI)
assert r["attribution"] == ["obs_b"] and r["attribution_preregistered"] == ["other"]
print("scoring tests passed")
