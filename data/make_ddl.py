"""Build the C0 context file: schema DDL with neutral column comments.

Comments describe physical columns only (what a column holds). They never say which column
to use for a business metric. The same file is the base of C0, C1 and C2.
Usage: python data/make_ddl.py data/tpcds_sf1.duckdb harness/context/ddl.sql
"""
import sys, duckdb

TABLES = ["store_sales", "store_returns", "catalog_sales", "catalog_returns", "web_sales",
          "web_returns", "inventory", "date_dim", "item", "customer", "customer_address",
          "warehouse"]

# suffix (after the table prefix) -> description; applies to the sales/returns/inventory tables
SUFFIX = {
 "sold_date_sk": "Date key of the sale (FK date_dim.d_date_sk); may be NULL",
 "sold_time_sk": "Time-of-day key of the sale (FK time_dim)",
 "ship_date_sk": "Date key on which the order line was shipped (FK date_dim.d_date_sk); may be NULL",
 "returned_date_sk": "Date key of the return (FK date_dim.d_date_sk); may be NULL",
 "return_time_sk": "Time-of-day key of the return", "returned_time_sk": "Time-of-day key of the return",
 "item_sk": "Item key (FK item.i_item_sk)",
 "customer_sk": "Customer key of the purchaser (FK customer.c_customer_sk); may be NULL",
 "bill_customer_sk": "Customer key of the bill-to customer (FK customer.c_customer_sk); may be NULL",
 "ship_customer_sk": "Customer key of the ship-to customer (FK customer.c_customer_sk); may be NULL",
 "refunded_customer_sk": "Customer key of the customer refunded",
 "returning_customer_sk": "Customer key of the customer who returned the goods",
 "cdemo_sk": "Customer demographics key", "hdemo_sk": "Household demographics key",
 "addr_sk": "Address key (FK customer_address)",
 "bill_cdemo_sk": "Bill-to customer demographics key", "bill_hdemo_sk": "Bill-to household demographics key",
 "bill_addr_sk": "Bill-to address key (FK customer_address.ca_address_sk)",
 "ship_cdemo_sk": "Ship-to customer demographics key", "ship_hdemo_sk": "Ship-to household demographics key",
 "ship_addr_sk": "Ship-to address key (FK customer_address.ca_address_sk)",
 "refunded_cdemo_sk": "Refunded customer demographics key", "refunded_hdemo_sk": "Refunded household demographics key",
 "refunded_addr_sk": "Refunded customer address key", "returning_cdemo_sk": "Returning customer demographics key",
 "returning_hdemo_sk": "Returning household demographics key", "returning_addr_sk": "Returning customer address key",
 "store_sk": "Store key (FK store)", "promo_sk": "Promotion key (FK promotion)", "reason_sk": "Return reason key",
 "ticket_number": "Store transaction (ticket) number; together with the item key identifies a line",
 "order_number": "Order number; together with the item key identifies a line",
 "quantity": "Units sold on the line", "return_quantity": "Units returned",
 "wholesale_cost": "Unit wholesale cost", "list_price": "Unit list price", "sales_price": "Unit price charged",
 "ext_discount_amt": "Extended discount amount for the line",
 "ext_sales_price": "Extended sales price for the line (before coupons and tax)",
 "ext_wholesale_cost": "Extended wholesale cost for the line", "ext_list_price": "Extended list price for the line",
 "ext_tax": "Extended tax for the line", "coupon_amt": "Coupon amount applied to the line",
 "ext_ship_cost": "Extended shipping cost for the line",
 "net_paid": "Amount paid for the line (after coupons, before tax and shipping)",
 "net_paid_inc_tax": "Amount paid for the line including tax",
 "net_paid_inc_ship": "Amount paid for the line including shipping",
 "net_paid_inc_ship_tax": "Amount paid for the line including shipping and tax",
 "net_profit": "Net profit for the line (amount paid less extended wholesale cost)",
 "return_amt": "Amount returned (excluding tax)", "return_amount": "Amount returned (excluding tax)",
 "return_tax": "Tax on the returned amount", "return_amt_inc_tax": "Amount returned including tax",
 "fee": "Fee charged on the return", "return_ship_cost": "Shipping cost of the return",
 "refunded_cash": "Cash refunded", "reversed_charge": "Charge reversed", "store_credit": "Store credit issued",
 "account_credit": "Account credit issued", "net_loss": "Net loss from the return",
 "call_center_sk": "Call center key", "catalog_page_sk": "Catalog page key", "ship_mode_sk": "Ship mode key",
 "warehouse_sk": "Warehouse key (FK warehouse.w_warehouse_sk)", "web_page_sk": "Web page key", "web_site_sk": "Web site key",
 "date_sk": "Snapshot date key (FK date_dim.d_date_sk)", "quantity_on_hand": "Units on hand at the snapshot date",
}
SPECIFIC = {
 "d_date_sk": "Surrogate date key", "d_date": "Calendar date", "d_year": "Calendar year",
 "d_moy": "Month of year (1-12)", "d_qoy": "Quarter of year (1-4)", "d_dom": "Day of month",
 "d_dow": "Day of week (0-6)", "d_day_name": "Day name", "d_month_seq": "Sequential month number",
 "d_week_seq": "Sequential week number", "d_quarter_seq": "Sequential quarter number",
 "d_fy_year": "Fiscal year", "d_fy_quarter_seq": "Fiscal quarter sequence", "d_fy_week_seq": "Fiscal week sequence",
 "d_quarter_name": "Calendar quarter name", "d_holiday": "Holiday flag (Y/N)", "d_weekend": "Weekend flag (Y/N)",
 "i_item_sk": "Surrogate item key", "i_item_id": "Business item identifier", "i_category": "Product category",
 "i_class": "Product class", "i_brand": "Brand", "i_current_price": "Current list price", "i_wholesale_cost": "Wholesale cost",
 "i_product_name": "Product name", "i_item_desc": "Item description",
 "c_customer_sk": "Surrogate customer key", "c_customer_id": "Business customer identifier",
 "c_birth_year": "Birth year", "c_first_name": "First name", "c_last_name": "Last name",
 "c_current_addr_sk": "Current address key (FK customer_address)", "c_email_address": "Email address",
 "ca_address_sk": "Surrogate address key", "ca_state": "State", "ca_city": "City", "ca_zip": "ZIP code", "ca_country": "Country",
 "w_warehouse_sk": "Surrogate warehouse key", "w_warehouse_name": "Warehouse name", "w_state": "State",
}
PREFIXES = ["ss_", "sr_", "cs_", "cr_", "ws_", "wr_", "inv_"]

def comment(col):
    if col in SPECIFIC: return SPECIFIC[col]
    for p in PREFIXES:
        if col.startswith(p):
            s = col[len(p):]
            if s in SUFFIX: return SUFFIX[s]
    base = col.split("_", 1)[1] if "_" in col else col
    return base.replace("_", " ").capitalize()

def main(db, out):
    con = duckdb.connect(db, read_only=True)
    lines = ["-- Schema of the available database (DuckDB). Columns carry a short description.",
             "-- Other TPC-DS tables exist in the generator but are not provided here.", ""]
    for t in TABLES:
        cols = con.execute("select column_name, data_type from information_schema.columns "
                           "where table_name=? order by ordinal_position", [t]).fetchall()
        lines.append(f"CREATE TABLE {t} (")
        for i, (c, ty) in enumerate(cols):
            sep = "," if i < len(cols) - 1 else ""
            lines.append(f"  {c} {ty}{sep}  -- {comment(c)}")
        lines.append(");\n")
    open(out, "w").write("\n".join(lines))
    print("wrote", out, len("\n".join(lines)), "chars")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
