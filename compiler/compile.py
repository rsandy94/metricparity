"""Deterministic compiler: contract metric -> SQL.

compile_metric(contract, metric, start, end, dim=None, top_n=None) returns a SQL string whose
result has columns (k, v): k is the dimension key ('all' when no dimension), v the metric value.
Same inputs always give the same text. Period semantics by metric kind:
  aggregate            rows whose time_field is in [start, end]
  trailing_distinct    as-of = end; rows with time_field in (end - window_days, end]
  first_event_distinct entity's first time_field over all history lies in [start, end]
  entity_share         per entity count of distinct units in [start, end]; share with >= min_units
  snapshot_last        rows at the last snapshot date in [start, end]
"""
import re
import yaml

VENDOR = "metricparity"


def load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def _ext(metric):
    for e in metric.get("nonportable_extensions", []):
        if e["vendor_name"] == VENDOR:
            return e["data"]
    raise ValueError(f"metric {metric['name']} has no {VENDOR} extension")


def _dataset_cte(ds):
    """CTE pair: <name>_raw is the dataset source; <name> exposes the declared fields."""
    cols = ",\n    ".join(f"{f['expression']['sql']} AS {f['name']}" for f in ds["fields"])
    return (f"{ds['name']}_raw AS (\n{_indent(ds['source'].strip())}\n),\n"
            f"{ds['name']} AS (\n  SELECT\n    {cols}\n  FROM {ds['name']}_raw\n)")


def _indent(s, n=2):
    return "\n".join(" " * n + l for l in s.splitlines())


def _strip_qualifier(expr, dataset):
    return re.sub(rf"\b{re.escape(dataset)}\.", "", expr)


def _field(ds, name):
    for f in ds["fields"]:
        if f["name"] == name:
            return f
    raise KeyError(f"field {name} not in dataset {ds['name']}")


def compile_metric(contract, metric_name, start, end, dim=None, top_n=None):
    metric = next(m for m in contract["metrics"] if m["name"] == metric_name)
    x = _ext(metric)
    ds = next(d for d in contract["datasets"] if d["name"] == x["dataset"])
    if dim is not None and dim not in x["dimensions"]:
        raise ValueError(f"dimension {dim} not allowed for {metric_name}: {x['dimensions']}")
    t = x["time_field"]
    kind = x["kind"]
    dim_expr = "'all'" if dim is None else _field(ds, dim)["name"]
    nm = ds["name"]
    rng = f"{t} BETWEEN DATE '{start}' AND DATE '{end}'"

    if kind == "aggregate":
        agg = _strip_qualifier(metric["expression"]["sql"], nm)
        where = [rng] + ([x["filter"]] if x.get("filter") else [])
        body = (f"SELECT {dim_expr} AS k, {agg} AS v\nFROM {nm}\nWHERE {' AND '.join(where)}\nGROUP BY 1")
    elif kind == "trailing_distinct":
        w = int(x["window_days"])
        body = (f"SELECT {dim_expr} AS k, COUNT(DISTINCT {x['entity']}) AS v\nFROM {nm}\n"
                f"WHERE {x['entity']} IS NOT NULL AND {t} > DATE '{end}' - INTERVAL {w} DAY AND {t} <= DATE '{end}'\nGROUP BY 1")
    elif kind == "first_event_distinct":
        dim_first = dim_expr if dim is None else re.sub(rf"\b{t}\b", "first_date", _field(ds, dim)["expression"]["sql"])
        body = (f"SELECT {dim_first} AS k, COUNT(*) AS v\nFROM (\n  SELECT {x['entity']}, MIN({t}) AS first_date\n  FROM {nm}\n"
                f"  WHERE {x['entity']} IS NOT NULL\n  GROUP BY 1\n) f\nWHERE first_date BETWEEN DATE '{start}' AND DATE '{end}'\nGROUP BY 1")
    elif kind == "entity_share":
        body = (f"SELECT k, 100.0 * AVG(CASE WHEN n >= {int(x['min_units'])} THEN 1.0 ELSE 0.0 END) AS v\nFROM (\n"
                f"  SELECT {dim_expr} AS k, {x['entity']}, COUNT(DISTINCT {x['unit']}) AS n\n  FROM {nm}\n"
                f"  WHERE {x['entity']} IS NOT NULL AND {rng}\n  GROUP BY 1, 2\n) e\nGROUP BY 1")
    elif kind == "snapshot_last":
        agg = _strip_qualifier(metric["expression"]["sql"], nm)
        body = (f"SELECT {dim_expr} AS k, {agg} AS v\nFROM {nm}\n"
                f"WHERE {t} = (SELECT MAX({t}) FROM {nm} WHERE {rng})\nGROUP BY 1")
    else:
        raise ValueError(f"unknown kind {kind}")

    sql = f"WITH\n{_dataset_cte(ds)}\n{body}"
    if top_n:
        sql += f"\nORDER BY v DESC, k ASC\nLIMIT {int(top_n)}"
    else:
        sql += "\nORDER BY k"
    return sql
