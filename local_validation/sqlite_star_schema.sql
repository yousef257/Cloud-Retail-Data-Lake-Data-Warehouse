-- SQLite stand-in for the Synapse dedicated SQL pool star schema (local validation only)
PRAGMA foreign_keys = OFF;
CREATE TABLE dim_date (
  date_key INTEGER PRIMARY KEY, full_date TEXT NOT NULL, year INTEGER, quarter INTEGER,
  month INTEGER, month_name TEXT, year_month TEXT, week_of_year INTEGER, day_of_month INTEGER,
  day_of_week INTEGER, day_name TEXT, is_weekend INTEGER);
CREATE TABLE dim_product (
  product_key INTEGER PRIMARY KEY, stock_code TEXT NOT NULL, description TEXT,
  median_unit_price REAL, product_type TEXT, is_merchandise INTEGER);
CREATE TABLE dim_customer (
  customer_key INTEGER PRIMARY KEY, customer_id TEXT NOT NULL, first_order_date TEXT,
  last_order_date TEXT, country TEXT);
CREATE TABLE dim_store (
  store_key INTEGER PRIMARY KEY, store_code TEXT NOT NULL, store_name TEXT, country TEXT,
  country_code TEXT, region TEXT, sub_region TEXT, channel TEXT);
CREATE TABLE fact_sales (
  sales_key INTEGER PRIMARY KEY, invoice_no TEXT NOT NULL, invoice_line_no INTEGER NOT NULL,
  date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
  invoice_ts TEXT NOT NULL,
  product_key INTEGER NOT NULL REFERENCES dim_product(product_key),
  customer_key INTEGER NOT NULL REFERENCES dim_customer(customer_key),
  store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
  quantity INTEGER NOT NULL, unit_price REAL NOT NULL, line_amount REAL NOT NULL,
  is_cancellation INTEGER NOT NULL);
CREATE INDEX ix_fact_date ON fact_sales(date_key);
CREATE INDEX ix_fact_product ON fact_sales(product_key);
CREATE INDEX ix_fact_customer ON fact_sales(customer_key);
CREATE INDEX ix_fact_store ON fact_sales(store_key);
