"""Emit catalog/metrics.yaml: canonical ("hand") SQL on raw TPC-DS tables plus every alternative.

Templates use placeholders filled by catalog/render.py:
  {start} {end}   period bounds (ISO dates)         {window} {late}  canonical parameters
  {K}  dimension key over the `l` (sales lines) or `inv` CTE      {KR} key over the `rt` (returns) CTE
  {KF} key over a first-purchase date `f`
`l`  = one row per sales line (all channels) with the matched return joined on ticket/order + item.
`rt` = one row per return.  `inv` = inventory snapshot rows.
This is written directly on raw tables and independently of the contract compiler.
"""
import yaml

CH = {  # channel, table alias prefix, order key, bill cust, ship cust, ship date, returns table cols
 "store":   dict(t="store_sales",   p="ss", ordp="S", ord="ss_ticket_number", bc="ss_customer_sk",      sc="ss_customer_sk",      shipd="NULL",
                 rt="store_returns", rj="r.sr_ticket_number = s.ss_ticket_number AND r.sr_item_sk = s.ss_item_sk", ra="r.sr_return_amt", rq="r.sr_return_quantity", rd="r.sr_returned_date_sk", ri="r.sr_item_sk"),
 "catalog": dict(t="catalog_sales", p="cs", ordp="C", ord="cs_order_number",  bc="cs_bill_customer_sk", sc="cs_ship_customer_sk", shipd="s.cs_ship_date_sk",
                 rt="catalog_returns", rj="r.cr_order_number = s.cs_order_number AND r.cr_item_sk = s.cs_item_sk", ra="r.cr_return_amount", rq="r.cr_return_quantity", rd="r.cr_returned_date_sk", ri="r.cr_item_sk"),
 "web":     dict(t="web_sales",     p="ws", ordp="W", ord="ws_order_number",  bc="ws_bill_customer_sk", sc="ws_ship_customer_sk", shipd="s.ws_ship_date_sk",
                 rt="web_returns",   rj="r.wr_order_number = s.ws_order_number AND r.wr_item_sk = s.ws_item_sk", ra="r.wr_return_amt", rq="r.wr_return_quantity", rd="r.wr_returned_date_sk", ri="r.wr_item_sk"),
}

def lines_cte():
    parts = []
    for ch, c in CH.items():
        p = c["p"]
        ship = "CAST(NULL AS DATE)" if ch == "store" else "sh.d_date"
        shj = "" if ch == "store" else f"\n    LEFT JOIN date_dim sh ON sh.d_date_sk = {c['shipd']}"
        parts.append(f"""  SELECT '{ch}' AS ch, d.d_date AS sold, {ship} AS ship, '{c['ordp']}' || s.{c['ord']} AS ord, s.{c['ord']} AS raw_ord,
         s.{p}_item_sk AS item, s.{c['bc']} AS bcust, s.{c['sc']} AS scust, s.{p}_sales_price AS sp, s.{p}_quantity AS qty,
         s.{p}_ext_sales_price AS ext_sales, s.{p}_ext_list_price AS ext_list, s.{p}_ext_discount_amt AS ext_disc,
         s.{p}_ext_wholesale_cost AS ext_whole, s.{p}_coupon_amt AS coupon, s.{p}_net_paid AS net_paid, s.{p}_net_profit AS net_profit,
         {c['ra']} AS ret_amt, {c['rq']} AS ret_qty,
         CAST(year(d.d_date) AS VARCHAR) || '-Q' || CAST(quarter(d.d_date) AS VARCHAR) AS qtr, i.i_category AS cat
    FROM {c['t']} s
    LEFT JOIN date_dim d ON d.d_date_sk = s.{p}_sold_date_sk{shj}
    LEFT JOIN item i ON i.i_item_sk = s.{p}_item_sk
    LEFT JOIN {c['rt']} r ON {c['rj']}""")
    return "l AS (\n" + "\n  UNION ALL\n".join(parts) + "\n)"

def returns_cte():
    parts = []
    for ch, c in CH.items():
        parts.append(f"""  SELECT '{ch}' AS ch, rd.d_date AS rdate, CAST(year(rd.d_date) AS VARCHAR) || '-Q' || CAST(quarter(rd.d_date) AS VARCHAR) AS rqtr,
         i.i_category AS cat, {c['ra']} AS ret_amt, {c['rq']} AS ret_qty
    FROM {c['rt']} r
    JOIN date_dim rd ON rd.d_date_sk = {c['rd']}
    LEFT JOIN item i ON i.i_item_sk = {c['ri']}""")
    return "rt AS (\n" + "\n  UNION ALL\n".join(parts) + "\n)"

INV_CTE = """inv AS (
  SELECT d.d_date AS snap, i.i_category AS cat, CAST(v.inv_warehouse_sk AS VARCHAR) AS wh, v.inv_quantity_on_hand AS qty
  FROM inventory v
  JOIN date_dim d ON d.d_date_sk = v.inv_date_sk
  LEFT JOIN item i ON i.i_item_sk = v.inv_item_sk
)"""

L, RT = lines_cte(), returns_cte()
PER = "sold BETWEEN DATE '{start}' AND DATE '{end}'"

def q_l(select, where=PER, group=True, extra_where=""):
    w = where + (" AND " + extra_where if extra_where else "")
    return f"WITH\n{L}\n{select}\nFROM l\nWHERE {w}" + ("\nGROUP BY 1" if group else "")

def sql_l(agg, extra_where=""):
    return q_l(f"SELECT {{K}} AS k, {agg} AS v", extra_where=extra_where)

def sql_lr(agg_gross, agg_ret, final):
    """Combine sales-by-sold-date (l) with returns-by-return-date (rt)."""
    return f"""WITH
{L},
{RT}
SELECT k, {final} AS v
FROM (
  SELECT {{K}} AS k, {agg_gross} AS g, 0 AS r FROM l WHERE {PER} GROUP BY 1
  UNION ALL
  SELECT {{KR}} AS k, 0 AS g, {agg_ret} AS r FROM rt WHERE rdate BETWEEN DATE '{{start}}' AND DATE '{{end}}' GROUP BY 1
)
GROUP BY 1"""

def sql_inv(inner, final=None):
    return f"WITH\n{INV_CTE}\n" + inner

def active(window, extra="", cust="bcust"):
    return sql_l(f"COUNT(DISTINCT {cust})",
        where=None) if False else (
        f"WITH\n{L}\nSELECT {{K}} AS k, COUNT(DISTINCT {cust}) AS v\nFROM l\n"
        f"WHERE {cust} IS NOT NULL AND sold > DATE '{{end}}' - INTERVAL {window} DAY AND sold <= DATE '{{end}}'{extra}\nGROUP BY 1")

def new_cust(extra="", per_channel=False):
    if per_channel:
        inner = "SELECT bcust, ch, MIN(sold) AS f FROM l WHERE bcust IS NOT NULL GROUP BY 1, 2"
        cnt = "COUNT(DISTINCT bcust)"
    else:
        inner = f"SELECT bcust, MIN(sold) AS f FROM l WHERE bcust IS NOT NULL{extra} GROUP BY 1"
        cnt = "COUNT(*)"
    return (f"WITH\n{L}\nSELECT {{KF}} AS k, {cnt} AS v\nFROM (\n  {inner}\n) x\n"
            f"WHERE f BETWEEN DATE '{{start}}' AND DATE '{{end}}'\nGROUP BY 1")

def repeat(unit="COUNT(DISTINCT ord)", per_channel=False):
    if per_channel:
        return f"""WITH
{L}
SELECT k, 100.0 * AVG(flag) AS v
FROM (
  SELECT k, bcust, MAX(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) AS flag
  FROM (
    SELECT {{K}} AS k, bcust, ch, {unit} AS n
    FROM l WHERE bcust IS NOT NULL AND {PER} GROUP BY 1, 2, 3
  ) a GROUP BY 1, 2
) b
GROUP BY 1"""
    return f"""WITH
{L}
SELECT k, 100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) AS v
FROM (
  SELECT {{K}} AS k, bcust, {unit} AS n
  FROM l WHERE bcust IS NOT NULL AND {PER} GROUP BY 1, 2
) a
GROUP BY 1"""

def inv_last(): return sql_inv("""SELECT {K} AS k, SUM(qty) AS v
FROM inv
WHERE snap = (SELECT MAX(snap) FROM inv WHERE snap BETWEEN DATE '{start}' AND DATE '{end}')
GROUP BY 1""")

def inv_agg(fn): return sql_inv(f"""SELECT k, {fn}(t) AS v
FROM (
  SELECT snap, {{K}} AS k, SUM(qty) AS t FROM inv
  WHERE snap BETWEEN DATE '{{start}}' AND DATE '{{end}}' GROUP BY 1, 2
) x
GROUP BY 1""")

LATE_W = "ch IN ('catalog', 'web') AND ship IS NOT NULL AND sold IS NOT NULL"
def late(days, order_level=False):
    if order_level:
        return f"""WITH
{L}
SELECT k, 100.0 * AVG(CASE WHEN mx > {days} THEN 1.0 ELSE 0.0 END) AS v
FROM (
  SELECT {{K}} AS k, ord, MAX(ship - sold) AS mx FROM l
  WHERE {LATE_W} AND {PER} GROUP BY 1, 2
) x
GROUP BY 1"""
    return q_l(f"SELECT {{K}} AS k, 100.0 * AVG(CASE WHEN ship - sold > {days} THEN 1.0 ELSE 0.0 END) AS v", extra_where=LATE_W)

DIMS = {  # dimension -> placeholder expressions
 None:            dict(K="'all'", KR="'all'", KF="'all'"),
 "channel":       dict(K="ch",   KR="ch",   KF=None),
 "quarter":       dict(K="qtr",  KR="rqtr", KF="CAST(year(f) AS VARCHAR) || '-Q' || CAST(quarter(f) AS VARCHAR)"),
 "item_category": dict(K="cat",  KR="cat",  KF=None),
 "warehouse":     dict(K="wh",   KR=None,   KF=None),
}
def dims(*names):
    m = {"none": DIMS[None]}
    for n in names: m[n] = DIMS[n]
    return m

def alt(id_, axes, desc, sql): return dict(id=id_, axes=axes, description=desc, sql=sql)
def obs(id_, axes, desc, sql):
    """Alternative first OBSERVED in pilot run 3 (SQL-verified: reports/run3_verification.json); added after the pilot,
    frozen before the full run. Kept separate from the pre-registered alternatives in all attribution tables."""
    return dict(id=id_, axes=axes, description=desc, sql=sql, source="observed_pilot_run3")

def first_sales_attr():
    return ("WITH x AS (\n  SELECT d.d_date AS f FROM customer c JOIN date_dim d ON d.d_date_sk = c.c_first_sales_date_sk\n)\n"
            "SELECT {KF} AS k, COUNT(*) AS v\nFROM x\nWHERE f BETWEEN DATE '{start}' AND DATE '{end}'\nGROUP BY 1")

CATALOG = [
 dict(id="gross_revenue", number=1, axes=["A1","A3","A4"], dims=dims("channel","quarter","item_category"), params={},
  canonical=dict(description="Sum ext_sales_price, all 3 channels, by sold date", sql=sql_l("SUM(ext_sales)")),
  alternatives=[
   alt("store_only", ["A1"], "Store channel only", sql_l("SUM(ext_sales)", "ch = 'store'")),
   alt("net_paid", ["A3"], "Sum net_paid instead of ext_sales_price", sql_l("SUM(net_paid)")),
   alt("price_x_qty", ["A3"], "Sum sales_price * quantity (differs from canonical only where quantity or sales_price is NULL but ext_sales_price is present)", sql_l("SUM(sp * qty)")),
  ]),
 dict(id="net_revenue", number=2, axes=["A2","A3","A4"], dims=dims("channel","quarter","item_category"), params={},
  canonical=dict(description="Gross revenue minus return_amt of returns matched to the sale (sale period), all channels", sql=sql_l("SUM(ext_sales) - SUM(COALESCE(ret_amt, 0))")),
  alternatives=[
   alt("return_date", ["A4"], "Gross by sold date minus returns by return date", sql_lr("SUM(ext_sales)", "SUM(ret_amt)", "SUM(g) - SUM(r)")),
   alt("net_paid_minus_returns", ["A3"], "net_paid minus matched returns", sql_l("SUM(net_paid) - SUM(COALESCE(ret_amt, 0))")),
   alt("ignore_returns", ["A2"], "Ignore returns (gross)", sql_l("SUM(ext_sales)")),
   obs("net_paid_ignore_returns", ["A2","A3"], "Sum net_paid, returns not subtracted", sql_l("SUM(net_paid)")),
   obs("rowwise_null_price", ["A8"], "Canonical, but subtracted line by line, so returns on lines with NULL ext_sales_price are dropped", sql_l("SUM(ext_sales - COALESCE(ret_amt, 0))")),
  ]),
 dict(id="orders", number=4, axes=["A1","A7"], dims=dims("channel","quarter"), params={},
  canonical=dict(description="Distinct ticket (store) / order number (catalog, web)", sql=sql_l("COUNT(DISTINCT ord)")),
  alternatives=[
   alt("count_lines", ["A7"], "Count sales lines", sql_l("COUNT(*)")),
   alt("store_only", ["A1"], "Store tickets only", sql_l("COUNT(DISTINCT ord)", "ch = 'store'")),
  ]),
 dict(id="average_order_value", number=5, axes=["A3","A7","A9"], dims=dims("channel","quarter"), params={},
  canonical=dict(description="Gross revenue / orders", sql=sql_l("SUM(ext_sales) / COUNT(DISTINCT ord)")),
  alternatives=[
   alt("avg_line_amount", ["A7","A9"], "Average of line amounts", sql_l("AVG(ext_sales)")),
   alt("net_paid_basis", ["A3"], "net_paid / orders", sql_l("SUM(net_paid) / COUNT(DISTINCT ord)")),
   obs("net_paid_pooled_order_numbers", ["A3","A7"], "net_paid / distinct order numbers pooled across channels (store, catalog and web numbers collide)", sql_l("SUM(net_paid) / COUNT(DISTINCT raw_ord)")),
  ]),
 dict(id="return_rate", number=7, axes=["A2","A4","A9"], dims=dims("channel","quarter","item_category"), params={},
  canonical=dict(description="Matched returned amount / gross revenue, sale period, percent", sql=sql_l("100.0 * SUM(COALESCE(ret_amt, 0)) / SUM(ext_sales)")),
  alternatives=[
   alt("return_period", ["A4"], "Returns by return date / gross by sold date, percent", sql_lr("SUM(ext_sales)", "SUM(ret_amt)", "100.0 * SUM(r) / SUM(g)")),
   alt("count_based", ["A2","A9"], "Returned lines / lines, percent", sql_l("100.0 * COUNT(ret_amt) / COUNT(*)")),
   obs("units_return_period", ["A3","A4"], "Returned units by return date / units sold by sold date, percent", sql_lr("SUM(qty)", "SUM(ret_qty)", "100.0 * SUM(r) / SUM(g)")),
  ]),
 dict(id="active_customers", number=9, axes=["A1","A5","A6"], dims=dims("channel"), params={"window": 90},
  canonical=dict(description="Distinct bill-to customers with a purchase in trailing {window} days ending on period end", sql=active("{window}")),
  alternatives=[
   alt("window_365", ["A6"], "365-day window", active(365)),
   alt("store_only", ["A1"], "Store purchases only, 90-day window", active(90, " AND ch = 'store'")),
   alt("ship_to_customer", ["A5"], "Ship-to customer instead of bill-to, 90-day window", active(90, cust="scust")),
   obs("purchase_in_period", ["A6"], "Distinct customers with a purchase inside the period itself", q_l("SELECT {K} AS k, COUNT(DISTINCT bcust) AS v", extra_where="bcust IS NOT NULL")),
  ]),
 dict(id="new_customers", number=10, axes=["A1","A4","A5"], dims=dims("quarter"), params={},
  canonical=dict(description="Customers whose first purchase in any channel is in the period", sql=new_cust()),
  alternatives=[
   alt("first_per_channel", ["A1"], "Customers whose first purchase within some channel is in the period", new_cust(per_channel=True)),
   alt("first_store_visit", ["A1"], "First store purchase in the period", new_cust(extra=" AND ch = 'store'")),
   obs("customer_first_sales_date", ["A12"], "customer.c_first_sales_date_sk falls in the period (stored attribute, not derived from sales; in TPC-DS it is synthetic and inconsistent with the sales tables)", first_sales_attr()),
  ]),
 dict(id="repeat_purchase_rate", number=11, axes=["A7","A9"], dims=dims("quarter"), params={},
  canonical=dict(description="Share of period customers with 2+ distinct orders, percent", sql=repeat()),
  alternatives=[
   alt("two_plus_lines", ["A7"], "2+ lines instead of 2+ orders", repeat("COUNT(*)")),
   alt("per_channel", ["A1","A7"], "2+ orders within a single channel", repeat(per_channel=True)),
  ]),
 dict(id="discount_rate", number=14, axes=["A3","A9"], dims=dims("channel","quarter","item_category"), params={},
  canonical=dict(description="ext_discount_amt / ext_list_price (ratio of sums), percent", sql=sql_l("100.0 * SUM(ext_disc) / SUM(ext_list)")),
  alternatives=[
   alt("include_coupons", ["A3"], "(ext_discount_amt + coupon_amt) / ext_list_price", sql_l("100.0 * (SUM(ext_disc) + SUM(coupon)) / SUM(ext_list)")),
   alt("avg_of_line_rates", ["A9"], "Average of per-line rates", sql_l("100.0 * AVG(ext_disc / NULLIF(ext_list, 0))")),
  ]),
 dict(id="gross_margin_pct", number=16, axes=["A3","A9"], dims=dims("channel","quarter","item_category"), params={},
  canonical=dict(description="(ext_sales_price - ext_wholesale_cost) / ext_sales_price, ratio of sums, percent", sql=sql_l("100.0 * (SUM(ext_sales) - SUM(ext_whole)) / SUM(ext_sales)")),
  alternatives=[
   alt("avg_line_margin", ["A9"], "Average of per-line margin", sql_l("100.0 * AVG((ext_sales - ext_whole) / NULLIF(ext_sales, 0))")),
   alt("net_profit_basis", ["A3"], "net_profit / net_paid", sql_l("100.0 * SUM(net_profit) / SUM(net_paid)")),
   obs("net_paid_minus_wholesale", ["A3"], "(net_paid - ext_wholesale_cost) / net_paid, ratio of sums", sql_l("100.0 * (SUM(net_paid) - SUM(ext_whole)) / SUM(net_paid)")),
  ]),
 dict(id="ending_inventory_units", number=17, axes=["A10"], dims=dims("warehouse","item_category"), params={},
  canonical=dict(description="Quantity on hand at the last snapshot in the period", sql=inv_last()),
  alternatives=[
   alt("avg_snapshots", ["A10"], "Average over snapshots of snapshot totals", inv_agg("AVG")),
   alt("sum_snapshots", ["A10"], "Sum of snapshot totals", inv_agg("SUM")),
  ]),
 dict(id="late_shipment_rate", number=19, axes=["A4","A7"], dims=dims("channel","quarter","item_category"), params={"late": 7},
  canonical=dict(description="Share of catalog+web lines shipped more than {late} days after sale, percent", sql=late("{late}")),
  alternatives=[
   alt("threshold_3", ["A4"], "More than 3 days", late(3)),
   alt("threshold_14", ["A4"], "More than 14 days", late(14)),
   alt("order_level", ["A7"], "Share of orders with any line shipped more than 7 days after sale", late(7, order_level=True)),
   obs("threshold_30", ["A4"], "More than 30 days", late(30)),
  ]),
]

class _Lit(str): pass
def _lit(dumper, s): return dumper.represent_scalar("tag:yaml.org,2002:str", str(s), style="|" if "\n" in s else None)
yaml.add_representer(str, _lit)

if __name__ == "__main__":
    with open("catalog/metrics.yaml", "w") as f:
        f.write("# Generated by catalog/build_catalog.py. Do not edit by hand.\n")
        f.write("# Axes legend: A1 channel scope, A2 returns netting, A3 amount column, A4 time anchor, A5 entity identity,\n")
        f.write("# A6 activity window, A7 grain/fan-out, A8 null handling, A9 ratio aggregation, A10 snapshot vs flow, A11 attribution,\n")
        f.write("# A12 stored attribute vs derived from facts (added after pilot run 3). Alternatives with source: observed_pilot_run3 were observed in the pilot, not pre-registered.\n")
        yaml.dump({"metrics": CATALOG}, f, sort_keys=False, width=140, default_flow_style=None)
    print("wrote", len(CATALOG), "metrics,", sum(len(m["alternatives"]) for m in CATALOG), "alternatives")
