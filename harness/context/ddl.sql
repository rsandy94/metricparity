-- Schema of the available database (DuckDB). Columns carry a short description.
-- Other TPC-DS tables exist in the generator but are not provided here.

CREATE TABLE store_sales (
  ss_sold_date_sk BIGINT,  -- Date key of the sale (FK date_dim.d_date_sk); may be NULL
  ss_sold_time_sk BIGINT,  -- Time-of-day key of the sale (FK time_dim)
  ss_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  ss_customer_sk BIGINT,  -- Customer key of the purchaser (FK customer.c_customer_sk); may be NULL
  ss_cdemo_sk BIGINT,  -- Customer demographics key
  ss_hdemo_sk BIGINT,  -- Household demographics key
  ss_addr_sk BIGINT,  -- Address key (FK customer_address)
  ss_store_sk BIGINT,  -- Store key (FK store)
  ss_promo_sk BIGINT,  -- Promotion key (FK promotion)
  ss_ticket_number BIGINT,  -- Store transaction (ticket) number; together with the item key identifies a line
  ss_quantity BIGINT,  -- Units sold on the line
  ss_wholesale_cost DECIMAL(7,2),  -- Unit wholesale cost
  ss_list_price DECIMAL(7,2),  -- Unit list price
  ss_sales_price DECIMAL(7,2),  -- Unit price charged
  ss_ext_discount_amt DECIMAL(7,2),  -- Extended discount amount for the line
  ss_ext_sales_price DECIMAL(7,2),  -- Extended sales price for the line (before coupons and tax)
  ss_ext_wholesale_cost DECIMAL(7,2),  -- Extended wholesale cost for the line
  ss_ext_list_price DECIMAL(7,2),  -- Extended list price for the line
  ss_ext_tax DECIMAL(7,2),  -- Extended tax for the line
  ss_coupon_amt DECIMAL(7,2),  -- Coupon amount applied to the line
  ss_net_paid DECIMAL(7,2),  -- Amount paid for the line (after coupons, before tax and shipping)
  ss_net_paid_inc_tax DECIMAL(7,2),  -- Amount paid for the line including tax
  ss_net_profit DECIMAL(7,2)  -- Net profit for the line (amount paid less extended wholesale cost)
);

CREATE TABLE store_returns (
  sr_returned_date_sk BIGINT,  -- Date key of the return (FK date_dim.d_date_sk); may be NULL
  sr_return_time_sk BIGINT,  -- Time-of-day key of the return
  sr_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  sr_customer_sk BIGINT,  -- Customer key of the purchaser (FK customer.c_customer_sk); may be NULL
  sr_cdemo_sk BIGINT,  -- Customer demographics key
  sr_hdemo_sk BIGINT,  -- Household demographics key
  sr_addr_sk BIGINT,  -- Address key (FK customer_address)
  sr_store_sk BIGINT,  -- Store key (FK store)
  sr_reason_sk BIGINT,  -- Return reason key
  sr_ticket_number BIGINT,  -- Store transaction (ticket) number; together with the item key identifies a line
  sr_return_quantity BIGINT,  -- Units returned
  sr_return_amt DECIMAL(7,2),  -- Amount returned (excluding tax)
  sr_return_tax DECIMAL(7,2),  -- Tax on the returned amount
  sr_return_amt_inc_tax DECIMAL(7,2),  -- Amount returned including tax
  sr_fee DECIMAL(7,2),  -- Fee charged on the return
  sr_return_ship_cost DECIMAL(7,2),  -- Shipping cost of the return
  sr_refunded_cash DECIMAL(7,2),  -- Cash refunded
  sr_reversed_charge DECIMAL(7,2),  -- Charge reversed
  sr_store_credit DECIMAL(7,2),  -- Store credit issued
  sr_net_loss DECIMAL(7,2)  -- Net loss from the return
);

CREATE TABLE catalog_sales (
  cs_sold_date_sk BIGINT,  -- Date key of the sale (FK date_dim.d_date_sk); may be NULL
  cs_sold_time_sk BIGINT,  -- Time-of-day key of the sale (FK time_dim)
  cs_ship_date_sk BIGINT,  -- Date key on which the order line was shipped (FK date_dim.d_date_sk); may be NULL
  cs_bill_customer_sk BIGINT,  -- Customer key of the bill-to customer (FK customer.c_customer_sk); may be NULL
  cs_bill_cdemo_sk BIGINT,  -- Bill-to customer demographics key
  cs_bill_hdemo_sk BIGINT,  -- Bill-to household demographics key
  cs_bill_addr_sk BIGINT,  -- Bill-to address key (FK customer_address.ca_address_sk)
  cs_ship_customer_sk BIGINT,  -- Customer key of the ship-to customer (FK customer.c_customer_sk); may be NULL
  cs_ship_cdemo_sk BIGINT,  -- Ship-to customer demographics key
  cs_ship_hdemo_sk BIGINT,  -- Ship-to household demographics key
  cs_ship_addr_sk BIGINT,  -- Ship-to address key (FK customer_address.ca_address_sk)
  cs_call_center_sk BIGINT,  -- Call center key
  cs_catalog_page_sk BIGINT,  -- Catalog page key
  cs_ship_mode_sk BIGINT,  -- Ship mode key
  cs_warehouse_sk BIGINT,  -- Warehouse key (FK warehouse.w_warehouse_sk)
  cs_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  cs_promo_sk BIGINT,  -- Promotion key (FK promotion)
  cs_order_number BIGINT,  -- Order number; together with the item key identifies a line
  cs_quantity BIGINT,  -- Units sold on the line
  cs_wholesale_cost DECIMAL(7,2),  -- Unit wholesale cost
  cs_list_price DECIMAL(7,2),  -- Unit list price
  cs_sales_price DECIMAL(7,2),  -- Unit price charged
  cs_ext_discount_amt DECIMAL(7,2),  -- Extended discount amount for the line
  cs_ext_sales_price DECIMAL(7,2),  -- Extended sales price for the line (before coupons and tax)
  cs_ext_wholesale_cost DECIMAL(7,2),  -- Extended wholesale cost for the line
  cs_ext_list_price DECIMAL(7,2),  -- Extended list price for the line
  cs_ext_tax DECIMAL(7,2),  -- Extended tax for the line
  cs_coupon_amt DECIMAL(7,2),  -- Coupon amount applied to the line
  cs_ext_ship_cost DECIMAL(7,2),  -- Extended shipping cost for the line
  cs_net_paid DECIMAL(7,2),  -- Amount paid for the line (after coupons, before tax and shipping)
  cs_net_paid_inc_tax DECIMAL(7,2),  -- Amount paid for the line including tax
  cs_net_paid_inc_ship DECIMAL(7,2),  -- Amount paid for the line including shipping
  cs_net_paid_inc_ship_tax DECIMAL(7,2),  -- Amount paid for the line including shipping and tax
  cs_net_profit DECIMAL(7,2)  -- Net profit for the line (amount paid less extended wholesale cost)
);

CREATE TABLE catalog_returns (
  cr_returned_date_sk BIGINT,  -- Date key of the return (FK date_dim.d_date_sk); may be NULL
  cr_returned_time_sk BIGINT,  -- Time-of-day key of the return
  cr_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  cr_refunded_customer_sk BIGINT,  -- Customer key of the customer refunded
  cr_refunded_cdemo_sk BIGINT,  -- Refunded customer demographics key
  cr_refunded_hdemo_sk BIGINT,  -- Refunded household demographics key
  cr_refunded_addr_sk BIGINT,  -- Refunded customer address key
  cr_returning_customer_sk BIGINT,  -- Customer key of the customer who returned the goods
  cr_returning_cdemo_sk BIGINT,  -- Returning customer demographics key
  cr_returning_hdemo_sk BIGINT,  -- Returning household demographics key
  cr_returning_addr_sk BIGINT,  -- Returning customer address key
  cr_call_center_sk BIGINT,  -- Call center key
  cr_catalog_page_sk BIGINT,  -- Catalog page key
  cr_ship_mode_sk BIGINT,  -- Ship mode key
  cr_warehouse_sk BIGINT,  -- Warehouse key (FK warehouse.w_warehouse_sk)
  cr_reason_sk BIGINT,  -- Return reason key
  cr_order_number BIGINT,  -- Order number; together with the item key identifies a line
  cr_return_quantity BIGINT,  -- Units returned
  cr_return_amount DECIMAL(7,2),  -- Amount returned (excluding tax)
  cr_return_tax DECIMAL(7,2),  -- Tax on the returned amount
  cr_return_amt_inc_tax DECIMAL(7,2),  -- Amount returned including tax
  cr_fee DECIMAL(7,2),  -- Fee charged on the return
  cr_return_ship_cost DECIMAL(7,2),  -- Shipping cost of the return
  cr_refunded_cash DECIMAL(7,2),  -- Cash refunded
  cr_reversed_charge DECIMAL(7,2),  -- Charge reversed
  cr_store_credit DECIMAL(7,2),  -- Store credit issued
  cr_net_loss DECIMAL(7,2)  -- Net loss from the return
);

CREATE TABLE web_sales (
  ws_sold_date_sk BIGINT,  -- Date key of the sale (FK date_dim.d_date_sk); may be NULL
  ws_sold_time_sk BIGINT,  -- Time-of-day key of the sale (FK time_dim)
  ws_ship_date_sk BIGINT,  -- Date key on which the order line was shipped (FK date_dim.d_date_sk); may be NULL
  ws_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  ws_bill_customer_sk BIGINT,  -- Customer key of the bill-to customer (FK customer.c_customer_sk); may be NULL
  ws_bill_cdemo_sk BIGINT,  -- Bill-to customer demographics key
  ws_bill_hdemo_sk BIGINT,  -- Bill-to household demographics key
  ws_bill_addr_sk BIGINT,  -- Bill-to address key (FK customer_address.ca_address_sk)
  ws_ship_customer_sk BIGINT,  -- Customer key of the ship-to customer (FK customer.c_customer_sk); may be NULL
  ws_ship_cdemo_sk BIGINT,  -- Ship-to customer demographics key
  ws_ship_hdemo_sk BIGINT,  -- Ship-to household demographics key
  ws_ship_addr_sk BIGINT,  -- Ship-to address key (FK customer_address.ca_address_sk)
  ws_web_page_sk BIGINT,  -- Web page key
  ws_web_site_sk BIGINT,  -- Web site key
  ws_ship_mode_sk BIGINT,  -- Ship mode key
  ws_warehouse_sk BIGINT,  -- Warehouse key (FK warehouse.w_warehouse_sk)
  ws_promo_sk BIGINT,  -- Promotion key (FK promotion)
  ws_order_number BIGINT,  -- Order number; together with the item key identifies a line
  ws_quantity BIGINT,  -- Units sold on the line
  ws_wholesale_cost DECIMAL(7,2),  -- Unit wholesale cost
  ws_list_price DECIMAL(7,2),  -- Unit list price
  ws_sales_price DECIMAL(7,2),  -- Unit price charged
  ws_ext_discount_amt DECIMAL(7,2),  -- Extended discount amount for the line
  ws_ext_sales_price DECIMAL(7,2),  -- Extended sales price for the line (before coupons and tax)
  ws_ext_wholesale_cost DECIMAL(7,2),  -- Extended wholesale cost for the line
  ws_ext_list_price DECIMAL(7,2),  -- Extended list price for the line
  ws_ext_tax DECIMAL(7,2),  -- Extended tax for the line
  ws_coupon_amt DECIMAL(7,2),  -- Coupon amount applied to the line
  ws_ext_ship_cost DECIMAL(7,2),  -- Extended shipping cost for the line
  ws_net_paid DECIMAL(7,2),  -- Amount paid for the line (after coupons, before tax and shipping)
  ws_net_paid_inc_tax DECIMAL(7,2),  -- Amount paid for the line including tax
  ws_net_paid_inc_ship DECIMAL(7,2),  -- Amount paid for the line including shipping
  ws_net_paid_inc_ship_tax DECIMAL(7,2),  -- Amount paid for the line including shipping and tax
  ws_net_profit DECIMAL(7,2)  -- Net profit for the line (amount paid less extended wholesale cost)
);

CREATE TABLE web_returns (
  wr_returned_date_sk BIGINT,  -- Date key of the return (FK date_dim.d_date_sk); may be NULL
  wr_returned_time_sk BIGINT,  -- Time-of-day key of the return
  wr_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  wr_refunded_customer_sk BIGINT,  -- Customer key of the customer refunded
  wr_refunded_cdemo_sk BIGINT,  -- Refunded customer demographics key
  wr_refunded_hdemo_sk BIGINT,  -- Refunded household demographics key
  wr_refunded_addr_sk BIGINT,  -- Refunded customer address key
  wr_returning_customer_sk BIGINT,  -- Customer key of the customer who returned the goods
  wr_returning_cdemo_sk BIGINT,  -- Returning customer demographics key
  wr_returning_hdemo_sk BIGINT,  -- Returning household demographics key
  wr_returning_addr_sk BIGINT,  -- Returning customer address key
  wr_web_page_sk BIGINT,  -- Web page key
  wr_reason_sk BIGINT,  -- Return reason key
  wr_order_number BIGINT,  -- Order number; together with the item key identifies a line
  wr_return_quantity BIGINT,  -- Units returned
  wr_return_amt DECIMAL(7,2),  -- Amount returned (excluding tax)
  wr_return_tax DECIMAL(7,2),  -- Tax on the returned amount
  wr_return_amt_inc_tax DECIMAL(7,2),  -- Amount returned including tax
  wr_fee DECIMAL(7,2),  -- Fee charged on the return
  wr_return_ship_cost DECIMAL(7,2),  -- Shipping cost of the return
  wr_refunded_cash DECIMAL(7,2),  -- Cash refunded
  wr_reversed_charge DECIMAL(7,2),  -- Charge reversed
  wr_account_credit DECIMAL(7,2),  -- Account credit issued
  wr_net_loss DECIMAL(7,2)  -- Net loss from the return
);

CREATE TABLE inventory (
  inv_date_sk BIGINT,  -- Snapshot date key (FK date_dim.d_date_sk)
  inv_item_sk BIGINT,  -- Item key (FK item.i_item_sk)
  inv_warehouse_sk BIGINT,  -- Warehouse key (FK warehouse.w_warehouse_sk)
  inv_quantity_on_hand INTEGER  -- Units on hand at the snapshot date
);

CREATE TABLE date_dim (
  d_date_sk BIGINT,  -- Surrogate date key
  d_date_id VARCHAR,  -- Date id
  d_date DATE,  -- Calendar date
  d_month_seq BIGINT,  -- Sequential month number
  d_week_seq BIGINT,  -- Sequential week number
  d_quarter_seq BIGINT,  -- Sequential quarter number
  d_year BIGINT,  -- Calendar year
  d_dow BIGINT,  -- Day of week (0-6)
  d_moy BIGINT,  -- Month of year (1-12)
  d_dom BIGINT,  -- Day of month
  d_qoy BIGINT,  -- Quarter of year (1-4)
  d_fy_year BIGINT,  -- Fiscal year
  d_fy_quarter_seq BIGINT,  -- Fiscal quarter sequence
  d_fy_week_seq BIGINT,  -- Fiscal week sequence
  d_day_name VARCHAR,  -- Day name
  d_quarter_name VARCHAR,  -- Calendar quarter name
  d_holiday VARCHAR,  -- Holiday flag (Y/N)
  d_weekend VARCHAR,  -- Weekend flag (Y/N)
  d_following_holiday VARCHAR,  -- Following holiday
  d_first_dom BIGINT,  -- First dom
  d_last_dom BIGINT,  -- Last dom
  d_same_day_ly BIGINT,  -- Same day ly
  d_same_day_lq BIGINT,  -- Same day lq
  d_current_day VARCHAR,  -- Current day
  d_current_week VARCHAR,  -- Current week
  d_current_month VARCHAR,  -- Current month
  d_current_quarter VARCHAR,  -- Current quarter
  d_current_year VARCHAR  -- Current year
);

CREATE TABLE item (
  i_item_sk BIGINT,  -- Surrogate item key
  i_item_id VARCHAR,  -- Business item identifier
  i_rec_start_date DATE,  -- Rec start date
  i_rec_end_date DATE,  -- Rec end date
  i_item_desc VARCHAR,  -- Item description
  i_current_price DECIMAL(7,2),  -- Current list price
  i_wholesale_cost DECIMAL(7,2),  -- Wholesale cost
  i_brand_id BIGINT,  -- Brand id
  i_brand VARCHAR,  -- Brand
  i_class_id BIGINT,  -- Class id
  i_class VARCHAR,  -- Product class
  i_category_id BIGINT,  -- Category id
  i_category VARCHAR,  -- Product category
  i_manufact_id BIGINT,  -- Manufact id
  i_manufact VARCHAR,  -- Manufact
  i_size VARCHAR,  -- Size
  i_formulation VARCHAR,  -- Formulation
  i_color VARCHAR,  -- Color
  i_units VARCHAR,  -- Units
  i_container VARCHAR,  -- Container
  i_manager_id BIGINT,  -- Manager id
  i_product_name VARCHAR  -- Product name
);

CREATE TABLE customer (
  c_customer_sk BIGINT,  -- Surrogate customer key
  c_customer_id VARCHAR,  -- Business customer identifier
  c_current_cdemo_sk BIGINT,  -- Current cdemo sk
  c_current_hdemo_sk BIGINT,  -- Current hdemo sk
  c_current_addr_sk BIGINT,  -- Current address key (FK customer_address)
  c_first_shipto_date_sk BIGINT,  -- First shipto date sk
  c_first_sales_date_sk BIGINT,  -- First sales date sk
  c_salutation VARCHAR,  -- Salutation
  c_first_name VARCHAR,  -- First name
  c_last_name VARCHAR,  -- Last name
  c_preferred_cust_flag VARCHAR,  -- Preferred cust flag
  c_birth_day BIGINT,  -- Birth day
  c_birth_month BIGINT,  -- Birth month
  c_birth_year BIGINT,  -- Birth year
  c_birth_country VARCHAR,  -- Birth country
  c_login VARCHAR,  -- Login
  c_email_address VARCHAR,  -- Email address
  c_last_review_date_sk INTEGER  -- Last review date sk
);

CREATE TABLE customer_address (
  ca_address_sk BIGINT,  -- Surrogate address key
  ca_address_id VARCHAR,  -- Address id
  ca_street_number VARCHAR,  -- Street number
  ca_street_name VARCHAR,  -- Street name
  ca_street_type VARCHAR,  -- Street type
  ca_suite_number VARCHAR,  -- Suite number
  ca_city VARCHAR,  -- City
  ca_county VARCHAR,  -- County
  ca_state VARCHAR,  -- State
  ca_zip VARCHAR,  -- ZIP code
  ca_country VARCHAR,  -- Country
  ca_gmt_offset DECIMAL(5,2),  -- Gmt offset
  ca_location_type VARCHAR  -- Location type
);

CREATE TABLE warehouse (
  w_warehouse_sk BIGINT,  -- Surrogate warehouse key
  w_warehouse_id VARCHAR,  -- Warehouse id
  w_warehouse_name VARCHAR,  -- Warehouse name
  w_warehouse_sq_ft BIGINT,  -- Warehouse sq ft
  w_street_number VARCHAR,  -- Street number
  w_street_name VARCHAR,  -- Street name
  w_street_type VARCHAR,  -- Street type
  w_suite_number VARCHAR,  -- Suite number
  w_city VARCHAR,  -- City
  w_county VARCHAR,  -- County
  w_state VARCHAR,  -- State
  w_zip VARCHAR,  -- Zip
  w_country VARCHAR,  -- Country
  w_gmt_offset DECIMAL(5,2)  -- Gmt offset
);
