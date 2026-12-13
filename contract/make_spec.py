"""Build the no-SQL contract used by condition C2spec: contract/v1_spec.yaml and contract/v2_spec.yaml.

Approved by Sandeep 2026-12-13 (fix 1 of the pre-full-run plan). The pilot's C2 contract carries working SQL
(dataset sources with the return matching, joins and NULL handling, and each metric's SQL expression), so C2 cannot
separate "the definition is written down" from "working SQL is handed over". The spec keeps every definitional
decision of the contract, in structured fields, and contains no SQL: no dataset `source`, no `expression.sql`,
no SQL filter strings. Parameters (window_days, late threshold) are read from the source contract, so v2_spec
changes exactly what v2 changes.

Usage: python contract/make_spec.py      (deterministic; writes both files)
"""
import copy, os, re, sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NULL_POLICY = ("Every total is taken separately over the rows where that column is known, and totals are combined "
               "only afterwards (ratio of sums, difference of sums). A sales line with a missing ext_sales_price "
               "still contributes its matched return, wholesale cost or discount to those totals. Rows with no sold "
               "date cannot be placed in a period and are left out of period results. Rows with no customer are "
               "left out of customer counts.")

SALES_LINEAGE = {
    "grain": "one row per sales line (ticket or order number + item) in store_sales, catalog_sales and web_sales",
    "channels": {
        "store": {"table": "store_sales", "column_prefix": "ss_", "order_number": "ss_ticket_number",
                  "bill_customer": "ss_customer_sk", "ship_customer": "ss_customer_sk", "ship_date": "none (store lines have no ship date)",
                  "returns_table": "store_returns", "return_match": ["sr_ticket_number = ss_ticket_number", "sr_item_sk = ss_item_sk"],
                  "return_amount": "sr_return_amt"},
        "catalog": {"table": "catalog_sales", "column_prefix": "cs_", "order_number": "cs_order_number",
                    "bill_customer": "cs_bill_customer_sk", "ship_customer": "cs_ship_customer_sk", "ship_date": "cs_ship_date_sk",
                    "returns_table": "catalog_returns", "return_match": ["cr_order_number = cs_order_number", "cr_item_sk = cs_item_sk"],
                    "return_amount": "cr_return_amount"},
        "web": {"table": "web_sales", "column_prefix": "ws_", "order_number": "ws_order_number",
                "bill_customer": "ws_bill_customer_sk", "ship_customer": "ws_ship_customer_sk", "ship_date": "ws_ship_date_sk",
                "returns_table": "web_returns", "return_match": ["wr_order_number = ws_order_number", "wr_item_sk = ws_item_sk"],
                "return_amount": "wr_return_amt"},
    },
    "dates": "sold_date and ship_date are the calendar date (date_dim.d_date) of <prefix>sold_date_sk and <prefix>ship_date_sk. "
             "Periods are calendar periods on that date.",
    "order_id": "Order identity is per channel: a store ticket and a catalog or web order with the same number are different orders.",
    "matched_return_amt": "Sum of the return amount of all returns matched to the line (same ticket/order number and item); "
                          "missing when the line has no return. Returns are counted with the sale they belong to, in the sale's period.",
    "item_category": "item.i_category of the line's item",
}

INVENTORY_LINEAGE = {
    "grain": "one row per inventory snapshot date, item and warehouse (table inventory)",
    "snapshot_date": "calendar date (date_dim.d_date) of inv_date_sk",
    "quantity_on_hand": "inv_quantity_on_hand",
    "warehouse": "inv_warehouse_sk, as text",
    "item_category": "item.i_category of inv_item_sk",
}

FIELD_DESC = {
    "channel": "store, catalog or web", "order_id": "channel + ticket/order number (see lineage.order_id)",
    "item_sk": "item key", "sold_date": "date of sale", "ship_date": "date shipped (catalog and web only)",
    "bill_customer_sk": "bill-to customer (store: ss_customer_sk)", "ship_customer_sk": "ship-to customer (store: ss_customer_sk)",
    "ext_sales_price": "<prefix>ext_sales_price", "ext_list_price": "<prefix>ext_list_price",
    "ext_discount_amt": "<prefix>ext_discount_amt", "ext_wholesale_cost": "<prefix>ext_wholesale_cost",
    "matched_return_amt": "see lineage.matched_return_amt", "item_category": "item.i_category",
    "quarter": "calendar quarter of sold_date, labelled like 2002-Q3",
    "snapshot_date": "inventory snapshot date", "quantity_on_hand": "units on hand at the snapshot",
    "warehouse": "warehouse key, as text",
}

def s(col): return {"sum": col}
MEASURES = {
    "gross_revenue": {"type": "total", "value": s("ext_sales_price")},
    "net_revenue": {"type": "difference", "minuend": s("ext_sales_price"), "subtrahend": s("matched_return_amt")},
    "orders": {"type": "count_distinct", "of": "order_id"},
    "average_order_value": {"type": "ratio", "numerator": s("ext_sales_price"), "denominator": {"count_distinct": "order_id"}},
    "return_rate": {"type": "ratio", "numerator": s("matched_return_amt"), "denominator": s("ext_sales_price"), "scale": "percent"},
    "active_customers": {"type": "count_distinct", "of": "bill_customer_sk"},
    "new_customers": {"type": "count_distinct", "of": "bill_customer_sk",
                      "condition": "the customer's first sold_date over all history, in any channel, is inside the period"},
    "repeat_purchase_rate": {"type": "share_of_entities", "entity": "bill_customer_sk", "population": "customers with at least one order in the period",
                             "qualifies_when": "2 or more distinct order_id in the period, across all channels", "scale": "percent"},
    "discount_rate": {"type": "ratio", "numerator": s("ext_discount_amt"), "denominator": s("ext_list_price"), "scale": "percent",
                      "note": "coupons are not included"},
    "gross_margin_pct": {"type": "ratio", "numerator": {"difference": [s("ext_sales_price"), s("ext_wholesale_cost")]},
                         "denominator": s("ext_sales_price"), "scale": "percent"},
    "ending_inventory_units": {"type": "total", "value": s("quantity_on_hand"), "at": "the last snapshot_date inside the period"},
    "late_shipment_rate": {"type": "share_of_rows", "population": "catalog and web lines with a known sold_date and ship_date",
                           "qualifies_when": "ship_date - sold_date > {late} days", "scale": "percent", "threshold_days": "{late}"},
}

def late_days(metric):
    m = re.search(r"> *(\d+) *THEN", metric["expression"]["sql"])
    assert m, metric["expression"]["sql"]
    return int(m.group(1))

def ext_block(metric):
    for e in metric.get("nonportable_extensions", []):
        if e["vendor_name"] == "metricparity": return e["data"]
    return {}

def spec(contract):
    c = copy.deepcopy(contract)
    c["name"] = contract["name"] + "_spec"
    c["description"] = contract["description"] + " Definitions only: this file contains no SQL."
    c["null_policy"] = NULL_POLICY
    for ds in c["datasets"]:
        ds.pop("source", None)
        ds["lineage"] = SALES_LINEAGE if ds["name"] == "sales_lines" else INVENTORY_LINEAGE
        for f in ds["fields"]:
            f.pop("expression", None)
            f["description"] = FIELD_DESC[f["name"]]
    for m in c["metrics"]:
        x = ext_block(m)
        meas = copy.deepcopy(MEASURES[m["name"]])
        if m["name"] == "late_shipment_rate":
            d = late_days(m)
            meas["qualifies_when"] = meas["qualifies_when"].format(late=d); meas["threshold_days"] = d
        m.pop("expression", None)
        m["measure"] = meas
        new_ext = {k: v for k, v in x.items() if k != "filter"}
        if x.get("filter"):   # SQL predicate in the source contract -> structured
            new_ext["filter"] = {"channel_in": ["catalog", "web"], "require_known": ["ship_date", "sold_date"]}
        m["nonportable_extensions"] = [{"vendor_name": "metricparity", "data": new_ext}]
    return c

def no_sql(obj, path="$"):
    """Fail if anything that looks like SQL survived."""
    bad = re.compile(r"\b(SELECT|FROM|JOIN|GROUP BY|COALESCE|CASE WHEN|SUM\(|COUNT\(|AVG\()", re.I)
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in ("sql", "source", "expression"), f"{path}.{k}"
            no_sql(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj): no_sql(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        assert not bad.search(obj), f"SQL-like text at {path}: {obj[:80]}"

def main():
    for v in ("v1", "v2"):
        src = yaml.safe_load(open(f"{ROOT}/contract/{v}.yaml"))
        out = spec(src); no_sql(out)
        with open(f"{ROOT}/contract/{v}_spec.yaml", "w") as f:
            f.write(f"# MetricParity semantic-layer contract, {v}, DEFINITIONS ONLY (no SQL). Generated by contract/make_spec.py from contract/{v}.yaml.\n")
            f.write("# Same field and metric names as the full contract (Apache Ossie core spec draft 0.3.0.dev0 naming); SQL replaced by structured definitions.\n")
            yaml.safe_dump(out, f, sort_keys=False, width=140, allow_unicode=True)
        print("wrote", f"contract/{v}_spec.yaml")

if __name__ == "__main__":
    main()
