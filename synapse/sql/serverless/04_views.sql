-- ============================================================================
-- Semantic views for business users (schema semantic) - built on lake.* external tables
-- ============================================================================
USE retail_lake;
GO

CREATE OR ALTER VIEW semantic.vw_sales_detail AS
SELECT f.sales_key, f.invoice_no, f.invoice_line_no, f.invoice_ts,
       d.full_date, d.year, d.quarter, d.month_name, d.year_month, d.day_name, d.is_weekend,
       p.stock_code, p.[description] AS product_description, p.product_type, p.is_merchandise,
       c.customer_id, c.country AS customer_country,
       s.store_name, s.country AS store_country, s.region, s.sub_region,
       f.quantity, f.unit_price, f.line_amount, f.is_cancellation
FROM lake.fact_sales f
JOIN lake.dim_date d     ON d.date_key     = f.date_key
JOIN lake.dim_product p  ON p.product_key  = f.product_key
JOIN lake.dim_customer c ON c.customer_key = f.customer_key
JOIN lake.dim_store s    ON s.store_key    = f.store_key;
GO

CREATE OR ALTER VIEW semantic.vw_monthly_revenue AS
SELECT d.year_month,
       SUM(CASE WHEN f.is_cancellation = 0 THEN f.line_amount ELSE 0 END) AS gross_sales,
       SUM(CASE WHEN f.is_cancellation = 1 THEN f.line_amount ELSE 0 END) AS returns_amount,
       SUM(f.line_amount)                                                AS net_revenue,
       COUNT_BIG(DISTINCT f.invoice_no)                                  AS invoices
FROM lake.fact_sales f JOIN lake.dim_date d ON d.date_key = f.date_key
GROUP BY d.year_month;
GO

CREATE OR ALTER VIEW semantic.vw_top_products AS
SELECT p.stock_code, p.[description], SUM(f.quantity) AS units_net, SUM(f.line_amount) AS net_revenue
FROM lake.fact_sales f JOIN lake.dim_product p ON p.product_key = f.product_key
WHERE p.is_merchandise = 1
GROUP BY p.stock_code, p.[description];
GO

CREATE OR ALTER VIEW semantic.vw_customer_summary AS
SELECT c.customer_id, c.country, c.first_order_date, c.last_order_date,
       COUNT_BIG(DISTINCT f.invoice_no) AS invoices, SUM(f.line_amount) AS net_revenue
FROM lake.fact_sales f JOIN lake.dim_customer c ON c.customer_key = f.customer_key
WHERE c.customer_key <> -1
GROUP BY c.customer_id, c.country, c.first_order_date, c.last_order_date;
GO

CREATE OR ALTER VIEW semantic.vw_dq_latest AS
SELECT r.* FROM lake.dq_results r
WHERE r.run_ts = (SELECT MAX(run_ts) FROM lake.dq_results);
GO

-- Smoke test
SELECT TOP 12 * FROM semantic.vw_monthly_revenue ORDER BY year_month;
