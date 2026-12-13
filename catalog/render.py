"""Fill a catalog SQL template: period, dimension, top-N, parameters."""
import yaml

def load(path="catalog/metrics.yaml"):
    return {m["id"]: m for m in yaml.safe_load(open(path))["metrics"]}

def render(metric, sql, start, end, dim=None, top_n=None, params=None):
    key = "none" if dim is None else dim
    if key not in metric["dims"]:
        raise ValueError(f"dimension {dim} not supported for {metric['id']}")
    p = dict(metric["params"]); p.update(params or {})
    sub = dict(start=start, end=end, **p)
    sub.update({k: v for k, v in metric["dims"][key].items() if v is not None})
    out = sql
    for k, v in sub.items():
        out = out.replace("{" + k + "}", str(v))
    assert "{" not in out.replace("{}", ""), f"unfilled placeholder in {metric['id']}: {out[out.index('{'):][:40]}"
    if top_n:
        # a NULL group (e.g. items with no category) has no name an answerer could give, so it is never ranked.
        # Canonical top-N answers never contained one (build_questions checks); this fixes alternatives such as q44 threshold_14.
        return f"SELECT * FROM (\n{out}\n) WHERE k IS NOT NULL ORDER BY v DESC, k ASC LIMIT {int(top_n)}"
    return f"SELECT * FROM (\n{out}\n) ORDER BY k"
