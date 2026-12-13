"""Compiler determinism: same inputs give byte-identical SQL, and v1 vs v2 differ only in the two drift metrics."""
import sys, os, itertools
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from compiler.compile import load, compile_metric

c1, c2 = load("contract/v1.yaml"), load("contract/v2.yaml")
changed = []
for m in c1["metrics"]:
    n = m["name"]
    a = compile_metric(c1, n, "2002-01-01", "2002-12-31")
    assert a == compile_metric(c1, n, "2002-01-01", "2002-12-31"), n
    if a != compile_metric(c2, n, "2002-01-01", "2002-12-31"):
        changed.append(n)
assert sorted(changed) == ["active_customers", "late_shipment_rate"], changed
print("ok: deterministic; v2 changes only", changed)
