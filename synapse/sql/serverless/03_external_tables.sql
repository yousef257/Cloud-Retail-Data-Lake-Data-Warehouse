-- ============================================================================
-- External tables over the CURATED Parquet files (serverless SQL, schema lake)
-- No data is copied: tables are metadata over files in ADLS Gen2.
-- ============================================================================
USE retail_lake;
GO

CREATE EXTERNAL TABLE lake.dim_date (
    date_key INT, full_date DATE, [year] SMALLINT, [quarter] TINYINT, [month] TINYINT,
    month_name VARCHAR(12), year_month CHAR(7), week_of_year TINYINT, day_of_month TINYINT,
    day_of_week TINYINT, day_name VARCHAR(12), is_weekend BIT
) WITH (LOCATION = 'dim_date/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO
CREATE EXTERNAL TABLE lake.dim_product (
    product_key INT, stock_code VARCHAR(30), [description] VARCHAR(400),
    median_unit_price DECIMAL(12,2), product_type VARCHAR(30), is_merchandise BIT
) WITH (LOCATION = 'dim_product/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO
CREATE EXTERNAL TABLE lake.dim_customer (
    customer_key INT, customer_id VARCHAR(20), first_order_date DATE, last_order_date DATE,
    country VARCHAR(60)
) WITH (LOCATION = 'dim_customer/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO
CREATE EXTERNAL TABLE lake.dim_store (
    store_key INT, store_code VARCHAR(10), store_name VARCHAR(100), country VARCHAR(60),
    country_code CHAR(2), region VARCHAR(40), sub_region VARCHAR(40), channel VARCHAR(20)
) WITH (LOCATION = 'dim_store/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO
CREATE EXTERNAL TABLE lake.fact_sales (
    sales_key BIGINT, invoice_no VARCHAR(20), invoice_line_no INT, date_key INT,
    invoice_ts DATETIME2(0), product_key INT, customer_key INT, store_key INT,
    quantity INT, unit_price DECIMAL(12,2), line_amount DECIMAL(14,2), is_cancellation BIT
) WITH (LOCATION = 'fact_sales/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO
CREATE EXTERNAL TABLE lake.dq_results (
    [check] VARCHAR(200), layer VARCHAR(20), severity VARCHAR(10), [status] VARCHAR(10),
    detail VARCHAR(500), run_ts DATETIME2(3)
) WITH (LOCATION = '_dq/dq_results/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet);
GO

-- Optional: CETAS materialises an aggregate back to the lake as Parquet (served by serverless SQL)
CREATE EXTERNAL TABLE lake.agg_monthly_store_sales
WITH (LOCATION = '_agg/monthly_store_sales/', DATA_SOURCE = ds_curated, FILE_FORMAT = ff_parquet)
AS
SELECT d.year_month, s.store_code, s.region,
       SUM(CASE WHEN f.is_cancellation = 0 THEN f.line_amount END) AS gross_sales,
       SUM(CASE WHEN f.is_cancellation = 1 THEN f.line_amount END) AS returns_amount,
       SUM(f.line_amount) AS net_sales,
       COUNT_BIG(DISTINCT f.invoice_no) AS invoices
FROM lake.fact_sales f
JOIN lake.dim_date d  ON d.date_key  = f.date_key
JOIN lake.dim_store s ON s.store_key = f.store_key
GROUP BY d.year_month, s.store_code, s.region;
GO
