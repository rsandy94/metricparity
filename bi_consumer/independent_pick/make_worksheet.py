"""Blind worksheet so that someone other than the question author chooses the BI-own definitions (fix 2, approved
by Sandeep 2026-12-13). In the pilot, the same person wrote the questions, the canonical definitions and the four
BI-own alternatives, and the C0 agent picked two of those four on its own (11 of its 64 BI-own agreements), so the
C0-vs-BI-own number depends on that one person's choice.

Writes:
  bi_consumer/independent_pick/worksheet.md   for the picker: per metric, the candidate definitions in a shuffled
                                              order labelled A, B, C ... with no hint which one is canonical
  bi_consumer/independent_pick/picks.yaml     the picker fills in one letter per metric (+ name, date, rationale)
  bi_consumer/independent_pick/.key.json      label -> catalog id (the picker must not open it)
Then: python bi_consumer/independent_pick/apply_picks.py  -> writes bi_consumer/bi_own.yaml (old one archived).
Deterministic: the shuffle uses a fixed seed per metric.
"""
import hashlib, json, os, random, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from catalog.render import load

OUT = os.path.join(ROOT, "bi_consumer", "independent_pick")
NAMES = {"gross_revenue": "Gross revenue", "net_revenue": "Net revenue", "orders": "Orders", "average_order_value": "Average order value",
         "return_rate": "Return rate", "active_customers": "Active customers", "new_customers": "New customers",
         "repeat_purchase_rate": "Repeat purchase rate", "discount_rate": "Discount rate", "gross_margin_pct": "Gross margin %",
         "ending_inventory_units": "Ending inventory units", "late_shipment_rate": "Late shipment rate"}

# Not offered: implementation slips and data artefacts, not definitions a dashboard team would choose; their descriptions
# also reveal the canonical. (customer_first_sales_date awaits Sandeep's decision on whether it is a defect.)
NOT_OFFERED = {"rowwise_null_price", "net_paid_pooled_order_numbers", "customer_first_sales_date"}

# Neutral wording for the picker: every option phrased the same way, none described relative to another.
TEXT = {
 "gross_revenue": {"canonical": "Sum of extended sales price, store + catalog + web, by sale date",
   "store_only": "Sum of extended sales price, store channel only, by sale date",
   "net_paid": "Sum of net paid (after coupons, before tax), store + catalog + web, by sale date",
   "price_x_qty": "Sum of unit sales price x quantity, store + catalog + web, by sale date"},
 "net_revenue": {"canonical": "Sales (ext_sales_price) minus the returns of those sales, counted in the sale's period",
   "return_date": "Sales (ext_sales_price) by sale date minus returns by return date",
   "net_paid_minus_returns": "Net paid minus the returns of those sales, counted in the sale's period",
   "ignore_returns": "Sales (ext_sales_price), returns not subtracted",
   "net_paid_ignore_returns": "Net paid (after coupons), returns not subtracted"},
 "orders": {"canonical": "Distinct store tickets + catalog orders + web orders", "count_lines": "Number of sales lines",
   "store_only": "Distinct store tickets only"},
 "average_order_value": {"canonical": "Total ext_sales_price / number of distinct orders", "avg_line_amount": "Average ext_sales_price per sales line",
   "net_paid_basis": "Total net paid / number of distinct orders"},
 "return_rate": {"canonical": "Returned amount of the period's sales / the period's sales amount (returns matched to the sale period), percent",
   "return_period": "Returned amount by return date / sales amount by sale date, percent",
   "count_based": "Share of the period's sales lines that were returned, percent",
   "units_return_period": "Units returned by return date / units sold by sale date, percent"},
 "active_customers": {"canonical": "Customers (bill-to) with a purchase in the 90 days up to the period end",
   "window_365": "Customers (bill-to) with a purchase in the 365 days up to the period end",
   "store_only": "Customers with a store purchase in the 90 days up to the period end",
   "ship_to_customer": "Ship-to customers with a purchase in the 90 days up to the period end",
   "purchase_in_period": "Customers (bill-to) with a purchase inside the period"},
 "new_customers": {"canonical": "Customers whose first-ever purchase, in any channel, is in the period",
   "first_per_channel": "Customers whose first purchase in at least one channel is in the period",
   "first_store_visit": "Customers whose first store purchase is in the period"},
 "repeat_purchase_rate": {"canonical": "Share of the period's customers with 2+ distinct orders in the period, percent",
   "two_plus_lines": "Share of the period's customers with 2+ sales lines in the period, percent",
   "per_channel": "Share of the period's customers with 2+ distinct orders within a single channel, percent"},
 "discount_rate": {"canonical": "Total discount amount / total list price, percent (coupons excluded)",
   "include_coupons": "(Total discount amount + total coupons) / total list price, percent",
   "avg_of_line_rates": "Average over sales lines of (discount / list price), percent"},
 "gross_margin_pct": {"canonical": "(Total ext_sales_price - total wholesale cost) / total ext_sales_price, percent",
   "avg_line_margin": "Average over sales lines of (sales price - wholesale cost) / sales price, percent",
   "net_profit_basis": "Total net profit / total net paid, percent",
   "net_paid_minus_wholesale": "(Total net paid - total wholesale cost) / total net paid, percent"},
 "ending_inventory_units": {"canonical": "Units on hand at the last weekly snapshot in the period",
   "avg_snapshots": "Average of the weekly units-on-hand totals in the period",
   "sum_snapshots": "Sum of the weekly units-on-hand totals in the period"},
 "late_shipment_rate": {"canonical": "Share of catalog + web lines shipped more than 7 days after the sale, percent",
   "threshold_3": "Share of catalog + web lines shipped more than 3 days after the sale, percent",
   "threshold_14": "Share of catalog + web lines shipped more than 14 days after the sale, percent",
   "threshold_30": "Share of catalog + web lines shipped more than 30 days after the sale, percent",
   "order_level": "Share of catalog + web orders with any line shipped more than 7 days after the sale, percent"},
}

def main():
    cat = load(os.path.join(ROOT, "catalog", "metrics.yaml"))
    key, lines = {}, []
    lines += ["# Pick the dashboard's definitions (blind)", "",
              "You are the analytics team that built the company's BI dashboard. For each metric below, pick the ONE definition",
              "your team would most plausibly have implemented. Any option may be picked, and options are in random order.",
              "Pick on your own judgment of common practice. Do not open `.key.json`, the questions file or the catalog.",
              "Write your letters in `picks.yaml`, with your name, the date and one line of reasoning per metric.", "",
              "Data: TPC-DS (retail sales through store, catalog and web; returns; inventory).", ""]
    picks = {"picker": "", "date": "", "relation_to_author": "", "picks": {}}
    for mid, m in cat.items():
        ids = ["canonical"] + [a["id"] for a in m["alternatives"] if a["id"] not in NOT_OFFERED]
        opts = [(i, TEXT[mid][i]) for i in ids]   # KeyError = a catalog alternative with no neutral wording yet
        rnd = random.Random(int(hashlib.sha256(mid.encode()).hexdigest()[:8], 16))
        rnd.shuffle(opts)
        key[mid] = {}
        lines += [f"## {NAMES.get(mid, mid)}", ""]
        for i, (oid, desc) in enumerate(opts):
            lab = chr(ord("A") + i); key[mid][lab] = oid
            lines.append(f"- **{lab}.** {desc}")
        lines.append("")
        picks["picks"][mid] = {"letter": "", "why": ""}
    open(os.path.join(OUT, "worksheet.md"), "w").write("\n".join(lines))
    json.dump(key, open(os.path.join(OUT, ".key.json"), "w"), indent=1)
    import yaml
    with open(os.path.join(OUT, "picks.yaml"), "w") as f:
        f.write("# Filled in by the independent picker. See worksheet.md.\n")
        yaml.safe_dump(picks, f, sort_keys=False)
    print("wrote worksheet.md, picks.yaml, .key.json for", len(key), "metrics")

if __name__ == "__main__":
    main()
