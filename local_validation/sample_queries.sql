-- Monthly net revenue
SELECT d.year_month, ROUND(SUM(f.line_amount),2) AS net_revenue,
       COUNT(DISTINCT f.invoice_no) AS invoices
FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
GROUP BY d.year_month ORDER BY d.year_month;
-- Top 10 stores (countries) by gross sales
SELECT s.store_name, s.region, ROUND(SUM(f.line_amount),2) AS gross_sales
FROM fact_sales f JOIN dim_store s ON s.store_key = f.store_key
WHERE f.is_cancellation = 0
GROUP BY s.store_name, s.region ORDER BY gross_sales DESC LIMIT 10;
-- Top 10 merchandise products by gross sales
SELECT p.stock_code, p.description, SUM(f.quantity) AS units, ROUND(SUM(f.line_amount),2) AS gross_sales
FROM fact_sales f JOIN dim_product p ON p.product_key = f.product_key
WHERE f.is_cancellation = 0 AND p.is_merchandise = 1
GROUP BY p.stock_code, p.description ORDER BY gross_sales DESC LIMIT 10;
-- Return rate by region
SELECT s.region,
       ROUND(-1.0*SUM(CASE WHEN f.is_cancellation=1 THEN f.line_amount ELSE 0 END) /
             SUM(CASE WHEN f.is_cancellation=0 THEN f.line_amount END)*100,2) AS return_rate_pct
FROM fact_sales f JOIN dim_store s ON s.store_key = f.store_key
GROUP BY s.region ORDER BY return_rate_pct DESC;
-- Identified vs guest customer revenue
SELECT CASE WHEN f.customer_key = -1 THEN 'Guest / unknown' ELSE 'Identified customer' END AS segment,
       ROUND(SUM(f.line_amount),2) AS net_revenue, COUNT(DISTINCT f.invoice_no) AS invoices
FROM fact_sales f GROUP BY segment;
-- Top 5 customers by net revenue
SELECT c.customer_id, c.country, ROUND(SUM(f.line_amount),2) AS net_revenue
FROM fact_sales f JOIN dim_customer c ON c.customer_key = f.customer_key
WHERE f.customer_key <> -1 GROUP BY c.customer_id, c.country ORDER BY net_revenue DESC LIMIT 5;
