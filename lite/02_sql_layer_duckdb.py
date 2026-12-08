"""Build DuckDB lake views, semantic views, and star-schema warehouse from ADLS Gen2."""
import os, sys
import duckdb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lake_store import AdlsStore

acct = sys.argv[1]
base = os.path.expanduser("~/lite_data")
store = AdlsStore(acct)

print("downloading lake files ...")
for zone in ("raw", "processed", "curated"):
    for p in store.list(zone):
        if p.startswith("_warehouse") or not p.endswith((".parquet", ".csv")):
            continue
        dest = os.path.join(base, zone, p); os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, "wb").write(store.read(zone, p))

db = os.path.join(base, "retail_dw.duckdb")
if os.path.exists(db): os.remove(db)
con = duckdb.connect(db)
q = con.execute

q("CREATE SCHEMA lake"); q("CREATE SCHEMA semantic"); q("CREATE SCHEMA dw")
for t in ("fact_sales", "dim_product", "dim_customer", "dim_store", "dim_date"):
    q(f"CREATE VIEW lake.{t} AS SELECT * FROM read_parquet('{base}/curated/{t}/*.parquet')")
q(f"CREATE VIEW lake.processed_sales AS SELECT * FROM read_parquet('{base}/processed/online_retail_clean/*/*/*.parquet', hive_partitioning=true)")
q(f"CREATE VIEW lake.rejected_rows AS SELECT * FROM read_parquet('{base}/processed/_rejected/*.parquet')")
q(f"CREATE VIEW lake.dq_results AS SELECT * FROM read_parquet('{base}/curated/_dq/dq_results/*.parquet')")
q(f"CREATE VIEW lake.raw_sales AS SELECT * FROM read_csv_auto('{base}/raw/online_retail/*/*.csv', header=true, all_varchar=true)")

q("""CREATE VIEW semantic.vw_monthly_revenue AS
SELECT d.year_month,
       SUM(CASE WHEN NOT f.is_cancellation THEN f.line_amount ELSE 0 END) AS gross_sales,
       SUM(CASE WHEN f.is_cancellation THEN f.line_amount ELSE 0 END)     AS returns_amount,
       SUM(f.line_amount) AS net_revenue, COUNT(DISTINCT f.invoice_no) AS invoices
FROM lake.fact_sales f JOIN lake.dim_date d ON d.date_key = f.date_key GROUP BY d.year_month""")
q("""CREATE VIEW semantic.vw_top_products AS
SELECT p.stock_code, p.description, SUM(f.quantity) AS units_net, SUM(f.line_amount) AS net_revenue
FROM lake.fact_sales f JOIN lake.dim_product p ON p.product_key = f.product_key
WHERE p.is_merchandise GROUP BY p.stock_code, p.description""")
q("""CREATE VIEW semantic.vw_customer_summary AS
SELECT c.customer_id, c.country, c.first_order_date, c.last_order_date,
       COUNT(DISTINCT f.invoice_no) AS invoices, SUM(f.line_amount) AS net_revenue
FROM lake.fact_sales f JOIN lake.dim_customer c ON c.customer_key = f.customer_key
WHERE c.customer_key <> -1 GROUP BY c.customer_id, c.country, c.first_order_date, c.last_order_date""")

q("""CREATE TABLE dw.dim_date (date_key INTEGER PRIMARY KEY, full_date DATE NOT NULL, year INTEGER, quarter INTEGER,
  month INTEGER, month_name VARCHAR, year_month VARCHAR, week_of_year INTEGER, day_of_month INTEGER,
  day_of_week INTEGER, day_name VARCHAR, is_weekend BOOLEAN)""")
q("""CREATE TABLE dw.dim_product (product_key INTEGER PRIMARY KEY, stock_code VARCHAR NOT NULL UNIQUE,
  description VARCHAR, median_unit_price DECIMAL(12,2), product_type VARCHAR, is_merchandise BOOLEAN)""")
q("""CREATE TABLE dw.dim_customer (customer_key INTEGER PRIMARY KEY, customer_id VARCHAR NOT NULL UNIQUE,
  first_order_date DATE, last_order_date DATE, country VARCHAR)""")
q("""CREATE TABLE dw.dim_store (store_key INTEGER PRIMARY KEY, store_code VARCHAR NOT NULL UNIQUE, store_name VARCHAR,
  country VARCHAR, country_code VARCHAR, region VARCHAR, sub_region VARCHAR, channel VARCHAR)""")
q("""CREATE TABLE dw.fact_sales (sales_key BIGINT PRIMARY KEY, invoice_no VARCHAR NOT NULL, invoice_line_no INTEGER NOT NULL,
  date_key INTEGER NOT NULL, invoice_ts TIMESTAMP NOT NULL, product_key INTEGER NOT NULL, customer_key INTEGER NOT NULL,
  store_key INTEGER NOT NULL, quantity INTEGER NOT NULL, unit_price DECIMAL(12,2) NOT NULL,
  line_amount DECIMAL(14,2) NOT NULL, is_cancellation BOOLEAN NOT NULL)""")
for t in ("dim_date", "dim_product", "dim_customer", "dim_store", "fact_sales"):
    q(f"INSERT INTO dw.{t} SELECT * FROM lake.{t}")
    print(f"loaded dw.{t}: {q(f'SELECT COUNT(*) FROM dw.{t}').fetchone()[0]:,} rows")

checks = {
 "row count dw.fact_sales = lake fact": "SELECT ABS((SELECT COUNT(*) FROM dw.fact_sales) - (SELECT COUNT(*) FROM lake.fact_sales))",
 "orphans fact.product_key":  "SELECT COUNT(*) FROM dw.fact_sales f LEFT JOIN dw.dim_product d USING (product_key) WHERE d.product_key IS NULL",
 "orphans fact.customer_key": "SELECT COUNT(*) FROM dw.fact_sales f LEFT JOIN dw.dim_customer d USING (customer_key) WHERE d.customer_key IS NULL",
 "orphans fact.store_key":    "SELECT COUNT(*) FROM dw.fact_sales f LEFT JOIN dw.dim_store d USING (store_key) WHERE d.store_key IS NULL",
 "orphans fact.date_key":     "SELECT COUNT(*) FROM dw.fact_sales f LEFT JOIN dw.dim_date d USING (date_key) WHERE d.date_key IS NULL",
 "unit_price > 0":            "SELECT COUNT(*) FROM dw.fact_sales WHERE unit_price <= 0",
 "sales qty > 0 / cancellations qty < 0": "SELECT COUNT(*) FROM dw.fact_sales WHERE (NOT is_cancellation AND quantity <= 0) OR (is_cancellation AND quantity >= 0)",
 "line_amount = quantity * unit_price":   "SELECT COUNT(*) FROM dw.fact_sales WHERE ABS(line_amount - ROUND(quantity * unit_price, 2)) > 0.005",
 "revenue dw = processed":    "SELECT CASE WHEN ABS((SELECT SUM(line_amount) FROM dw.fact_sales) - (SELECT SUM(quantity * unit_price) FROM lake.processed_sales)) < 1 THEN 0 ELSE 1 END",
}
failed = 0
print("\nwarehouse data-quality checks")
for name, sql in checks.items():
    v = q(sql).fetchone()[0]; ok = (v == 0); failed += (not ok)
    print(f"  {'PASS' if ok else 'FAIL':4}  {name}  (violations: {v})")

print("\nmonthly net revenue (first 6 months)")
print(q("SELECT year_month, ROUND(net_revenue,2) AS net_revenue, invoices FROM semantic.vw_monthly_revenue ORDER BY 1 LIMIT 6").df().to_string(index=False))
print("\ntop 5 stores by gross sales")
print(q("""SELECT s.store_name, ROUND(SUM(f.line_amount),2) AS gross_sales FROM dw.fact_sales f
           JOIN dw.dim_store s USING (store_key) WHERE NOT f.is_cancellation GROUP BY 1 ORDER BY 2 DESC LIMIT 5""").df().to_string(index=False))
con.close()

with open(db, "rb") as fh:
    store.write("curated", "_warehouse/retail_dw.duckdb", fh)
print("\nwarehouse file uploaded to curated/_warehouse/retail_dw.duckdb")
sys.exit(1 if failed else 0)
