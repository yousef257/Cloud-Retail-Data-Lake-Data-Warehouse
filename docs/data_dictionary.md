# Data Dictionary

## fact_sales

Grain: one invoice line.

Rows: 1,038,799

| Column | Type | Description |
|---|---|---|
| sales_key | int64 | Surrogate key (ordered by invoice_ts, invoice_no, line) |
| invoice_no | str | Degenerate dimension; 'C' prefix = cancellation |
| invoice_line_no | int64 | Line number within invoice |
| date_key | int64 | FK dim_date (yyyymmdd) |
| invoice_ts | str | Invoice timestamp (line level) |
| product_key | int64 | FK dim_product |
| customer_key | int64 | FK dim_customer (-1 = guest/unknown) |
| store_key | int64 | FK dim_store |
| quantity | int64 | Units; negative for cancellations |
| unit_price | float64 | Unit price (GBP) |
| line_amount | float64 | quantity x unit_price (negative for returns) |
| is_cancellation | bool | True when invoice_no starts with C |

## dim_product

One row per stock code.

Rows: 4,759

| Column | Type | Description |
|---|---|---|
| product_key | int64 | Surrogate key |
| stock_code | str | Natural key (upper-cased) |
| description | str | Most frequent description for the code |
| median_unit_price | float64 | Median selling price |
| product_type | str | Merchandise / Shipping / Fee / Adjustment / Discount / Gift Voucher / ... |
| is_merchandise | bool | True for real catalogue items |

## dim_customer

One row per customer id + Unknown member (-1). SCD type 1.

Rows: 5,940

| Column | Type | Description |
|---|---|---|
| customer_key | int64 | Surrogate key (-1 = unknown) |
| customer_id | str | Natural key |
| first_order_date | str | First purchase date |
| last_order_date | str | Last purchase date |
| country | str | Most frequent country |

## dim_store

One online storefront per invoice country (source has no physical stores).

Rows: 43

| Column | Type | Description |
|---|---|---|
| store_key | int64 | Surrogate key |
| store_code | str | WEB-<ISO code> |
| store_name | str | Online Store - <country> |
| country | str | Country |
| country_code | str | ISO-2 (from reference JSON) |
| region | str | Region |
| sub_region | str | Sub-region |
| channel | str | Always Online |

## dim_date

Calendar 2009-01-01 .. 2011-12-31.

Rows: 1,095

| Column | Type | Description |
|---|---|---|
| date_key | int64 | yyyymmdd |
| full_date | str | Date |
| year | int64 |  |
| quarter | int64 |  |
| month | int64 |  |
| month_name | str |  |
| year_month | str | yyyy-MM |
| week_of_year | int64 | ISO week |
| day_of_month | int64 |  |
| day_of_week | int64 | 1 = Monday |
| day_name | str |  |
| is_weekend | bool | Sat/Sun |
