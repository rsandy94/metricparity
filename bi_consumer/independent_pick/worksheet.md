# Pick the dashboard's definitions (blind)

You are the analytics team that built the company's BI dashboard. For each metric below, pick the ONE definition
your team would most plausibly have implemented. Any option may be picked, and options are in random order.
Pick on your own judgment of common practice. Do not open `.key.json`, the questions file or the catalog.
Write your letters in `picks.yaml`, with your name, the date and one line of reasoning per metric.

Data: TPC-DS (retail sales through store, catalog and web; returns; inventory).

## Gross revenue

- **A.** Sum of extended sales price, store channel only, by sale date
- **B.** Sum of unit sales price x quantity, store + catalog + web, by sale date
- **C.** Sum of net paid (after coupons, before tax), store + catalog + web, by sale date
- **D.** Sum of extended sales price, store + catalog + web, by sale date

## Net revenue

- **A.** Sales (ext_sales_price) minus the returns of those sales, counted in the sale's period
- **B.** Sales (ext_sales_price) by sale date minus returns by return date
- **C.** Net paid (after coupons), returns not subtracted
- **D.** Sales (ext_sales_price), returns not subtracted
- **E.** Net paid minus the returns of those sales, counted in the sale's period

## Orders

- **A.** Distinct store tickets only
- **B.** Distinct store tickets + catalog orders + web orders
- **C.** Number of sales lines

## Average order value

- **A.** Total ext_sales_price / number of distinct orders
- **B.** Total net paid / number of distinct orders
- **C.** Average ext_sales_price per sales line

## Return rate

- **A.** Units returned by return date / units sold by sale date, percent
- **B.** Returned amount of the period's sales / the period's sales amount (returns matched to the sale period), percent
- **C.** Returned amount by return date / sales amount by sale date, percent
- **D.** Share of the period's sales lines that were returned, percent

## Active customers

- **A.** Customers with a store purchase in the 90 days up to the period end
- **B.** Customers (bill-to) with a purchase inside the period
- **C.** Ship-to customers with a purchase in the 90 days up to the period end
- **D.** Customers (bill-to) with a purchase in the 90 days up to the period end
- **E.** Customers (bill-to) with a purchase in the 365 days up to the period end

## New customers

- **A.** Customers whose first store purchase is in the period
- **B.** Customers whose first purchase in at least one channel is in the period
- **C.** Customers whose first-ever purchase, in any channel, is in the period

## Repeat purchase rate

- **A.** Share of the period's customers with 2+ distinct orders within a single channel, percent
- **B.** Share of the period's customers with 2+ distinct orders in the period, percent
- **C.** Share of the period's customers with 2+ sales lines in the period, percent

## Discount rate

- **A.** Average over sales lines of (discount / list price), percent
- **B.** Total discount amount / total list price, percent (coupons excluded)
- **C.** (Total discount amount + total coupons) / total list price, percent

## Gross margin %

- **A.** (Total net paid - total wholesale cost) / total net paid, percent
- **B.** Total net profit / total net paid, percent
- **C.** Average over sales lines of (sales price - wholesale cost) / sales price, percent
- **D.** (Total ext_sales_price - total wholesale cost) / total ext_sales_price, percent

## Ending inventory units

- **A.** Units on hand at the last weekly snapshot in the period
- **B.** Average of the weekly units-on-hand totals in the period
- **C.** Sum of the weekly units-on-hand totals in the period

## Late shipment rate

- **A.** Share of catalog + web lines shipped more than 14 days after the sale, percent
- **B.** Share of catalog + web lines shipped more than 30 days after the sale, percent
- **C.** Share of catalog + web orders with any line shipped more than 7 days after the sale, percent
- **D.** Share of catalog + web lines shipped more than 3 days after the sale, percent
- **E.** Share of catalog + web lines shipped more than 7 days after the sale, percent
