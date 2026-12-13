# Changelog

All design changes, fixes and drops are logged here (brief section 3, 4.3, 8).

## 2026-12-13 — Setup
- Python 3.13.18; DuckDB 2.0.1 (pinned in `requirements.lock.txt`).
- **tpcds extension install deviation (approved by Sandeep):** `INSTALL tpcds` fails through the
  environment proxy. The extension was instead downloaded with curl from
  `https://extensions.duckdb.org/v2.0.1/linux_amd64/tpcds.duckdb_extension.gz`, gunzipped, and
  installed from the local file (`INSTALL '<path>'`). SHA-256 of the unzipped file:
  `dfbad88e0d557e03e97014b0cd8284da6d1870e9b51ef3d8b597a81b3d4a8d6c`.
- TPC-DS SF1 generated with `CALL dsdgen(sf=1)` via `data/generate_tpcds.py`. No seed parameter is
  exposed by DuckDB's dsdgen; output is deterministic for a given DuckDB version and sf. Row counts
  match the standard SF1 sizes (e.g. store_sales 2,880,404; catalog_sales 1,441,548; web_sales 719,384).
- Raw data (`data/*.duckdb`) is git-ignored; only generation scripts are committed.

## 2026-12-13 — Contract, compiler, catalog, questions (pre-run; no model has been run)

### Spec alignment
- OSI has been renamed **Apache Ossie** (`open-semantic-interchange/OSI`, core spec draft 0.3.0.dev0, not "v0.1").
  Contract field names follow it (`datasets[name, source, primary_key, fields[expression.sql, dimension.is_time, datatype]]`,
  `metrics[name, expression.sql, description]`). Ossie's portable SQL has no as-of window, cohort or snapshot
  semantics, so metrics 9, 10, 11, 17 carry `kind` + parameters in a `metricparity` `nonportable_extensions` block;
  the compiler reads that block. Dataset `source` is a SQL query (allowed by the spec) that unions the three channels.

### Schema differences found against the brief
- DuckDB's TPC-DS tables have **no column comments**; C0 needs them, so `data/make_ddl.py` writes neutral
  physical descriptions (no metric guidance). Only 12 of 24 tables are described in the DDL
  (3 sales, 3 returns, inventory, date_dim, item, customer, customer_address, warehouse). The per-run DB copy
  must contain the same 12 tables (to do in harness).
- Catalog returns amount column is `cr_return_amount` (store/web: `*_return_amt`).
- Store sales have a single customer (`ss_customer_sk`) and no ship date: for store lines bill-to = ship-to and
  ship date is NULL. A5 therefore only differs for catalog/web; late shipment rate covers catalog + web only.
- Sales: (ticket/order, item) is unique in all three sales and three returns tables and no return is orphaned,
  so "matched return" has no fan-out; any double counting would come from an answerer's own joins.

### Data quirks (affect ground truth and the model under test)
- **`date_dim.d_qoy` / `d_quarter_name` are wrong on the first day of each quarter** (450 rows; e.g. 2001-04-01 has
  d_qoy=1, '2001Q1'). Ground truth uses calendar quarters from `d_date`. An answerer who filters `d_year`+`d_qoy`
  will be off by one day per quarter boundary. My first hand SQL used `d_qoy`; the hand-vs-compiler check caught it
  (q11, q15 disagreed) and the hand SQL was fixed. Left as a natural trap; flagged for Sandeep (see report proposals).
- About 4.5% of store rows have NULL customer, sold date, quantity and list/discount amounts; ~4.5% of catalog and
  web sold/ship/customer keys are NULL (A8). Rows with a NULL sold date cannot be placed in a period and are excluded.
- Store `ext_discount_amt` is not list minus sales price (it tracks the coupon amount); catalog/web are exactly list minus sales.
- Gross margin is negative overall (-16% in 2002): synthetic wholesale cost often exceeds sales price.
- Ship lag is synthetic (catalog 2-90 days, web 1-120 days), so ~93% of lines are "late" at 7 days.
- `price_x_qty` alternative for metric 1 is NOT identical to canonical (earlier I believed it was; the check ignored NULLs):
  it differs where quantity or unit price is NULL but ext_sales_price is present.
- `inventory`: weekly snapshots; 5% NULL quantity_on_hand; warehouse 5 has NULL name, so the warehouse dimension is the key.

### Definition choices where the brief was open (fixed before any run)
- Active customers: window is `(end - N days, end]`; as-of date is the period end; NULL customers excluded.
- New customers: first purchase over all history, bill-to customer, NULL customers excluded. Alternatives:
  first purchase within some channel in period; first store purchase in period.
- Repeat rate: customers with >=1 order in period (NULL customer excluded); alternatives: 2+ lines; 2+ orders within one channel.
- Return rate canonical: matched returns of period sales / gross of period sales, percent. Count-based alt: returned lines / lines.
- Late shipment: lines with both dates known, catalog + web, sold in period; order-level alt: share of orders with any line late.
- Gross margin `net_profit basis` = net_profit / net_paid. Discount `include_coupons` = (SUM ext_discount_amt + SUM coupon_amt) / SUM ext_list_price.
- Percent metrics are in percent units; "period-over-period" answers are the relative percent change (current/prior - 1) * 100.
- Metric 1 lists axis A4 but no A4 alternative, and metrics 2, 5, 14, 16 similarly list axes with no matching alternative;
  tags follow the alternatives actually listed. Not changed; candidate design change.

### Questions
- 50 questions: 45 answerable (8 drift on metrics 9 and 19), 5 out of scope. File has one extra field `query`
  (structured spec used by the BI consumer and scorer; never shown to the model).
- Out-of-scope: the brief's example "customer age" is answerable (`c_birth_year` exists), so it was not used.
  Used: marketing spend/ROI, NPS by store, competitor prices, web conversion rate, supplier lead times.
- Drift convention: `expected` is the v1 answer (main grid, all conditions); `drift.v2_expected` is the answer under contract v2.
  The C1 (v1 glossary) runs on the 8 drift questions double as the "stale" arm; the 8 extra runs are C2 with contract v2.
- **Questions changed before any run (ground-truth ill-posed, not result-driven):** q19 (return rate, top-3 categories 2001)
  and q27 (discount rate, top-3 categories 2001) had the NULL-category group ranked first, which has no name an answerer
  could give. Replaced with a by-quarter breakdown (q19) and a top-2-quarters question (q27).
- No question dropped. Hand SQL vs compiled SQL agree to 6 significant figures (rel 1e-6) on 45/45 answerable
  questions, and on the 8 drift questions under v2 (`reports/ground_truth_check.json`).
- Caveat: "hand SQL" is the catalog canonical SQL, written on raw tables with per-channel macros, by the same author
  as the compiler. The check finds implementation bugs (it found the d_qoy one) but not shared conceptual errors.
