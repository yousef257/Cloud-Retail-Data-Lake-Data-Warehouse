-- ============================================================================
-- Synapse DEDICATED SQL pool (warehouse) - star schema
-- Schemas: stg (landing from lake) / dw (dimensional model) / ops (load + DQ logs)
-- Sizing note: ~1M fact rows is far below the ~60M rows needed for good columnstore
-- compression on 60 distributions, so the fact uses a clustered B-tree index on date_key
-- with ROUND_ROBIN. Switch to HASH(product_key) + CLUSTERED COLUMNSTORE once volume > ~60M rows.
-- ============================================================================
CREATE SCHEMA stg;
GO
CREATE SCHEMA dw;
GO
CREATE SCHEMA ops;
GO

-- ------------------------------------------------------------------ staging (heap, round robin)
CREATE TABLE stg.dim_date (date_key INT, full_date DATE, [year] SMALLINT, [quarter] TINYINT, [month] TINYINT,
    month_name VARCHAR(12), year_month CHAR(7), week_of_year TINYINT, day_of_month TINYINT,
    day_of_week TINYINT, day_name VARCHAR(12), is_weekend BIT)
WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
CREATE TABLE stg.dim_product (product_key INT, stock_code VARCHAR(30), [description] VARCHAR(400),
    median_unit_price DECIMAL(12,2), product_type VARCHAR(30), is_merchandise BIT)
WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
CREATE TABLE stg.dim_customer (customer_key INT, customer_id VARCHAR(20), first_order_date DATE,
    last_order_date DATE, country VARCHAR(60))
WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
CREATE TABLE stg.dim_store (store_key INT, store_code VARCHAR(10), store_name VARCHAR(100), country VARCHAR(60),
    country_code CHAR(2), region VARCHAR(40), sub_region VARCHAR(40), channel VARCHAR(20))
WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
CREATE TABLE stg.fact_sales (sales_key BIGINT, invoice_no VARCHAR(20), invoice_line_no INT, date_key INT,
    invoice_ts DATETIME2(0), product_key INT, customer_key INT, store_key INT, quantity INT,
    unit_price DECIMAL(12,2), line_amount DECIMAL(14,2), is_cancellation BIT)
WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
GO

-- ------------------------------------------------------------------ dimensions (replicated)
CREATE TABLE dw.dim_date (
    date_key INT NOT NULL, full_date DATE NOT NULL, [year] SMALLINT NOT NULL, [quarter] TINYINT NOT NULL,
    [month] TINYINT NOT NULL, month_name VARCHAR(12) NOT NULL, year_month CHAR(7) NOT NULL,
    week_of_year TINYINT NOT NULL, day_of_month TINYINT NOT NULL, day_of_week TINYINT NOT NULL,
    day_name VARCHAR(12) NOT NULL, is_weekend BIT NOT NULL,
    CONSTRAINT pk_dim_date PRIMARY KEY NONCLUSTERED (date_key) NOT ENFORCED)
WITH (DISTRIBUTION = REPLICATE, CLUSTERED INDEX (date_key));

CREATE TABLE dw.dim_product (
    product_key INT NOT NULL, stock_code VARCHAR(30) NOT NULL, [description] VARCHAR(400) NOT NULL,
    median_unit_price DECIMAL(12,2) NULL, product_type VARCHAR(30) NOT NULL, is_merchandise BIT NOT NULL,
    CONSTRAINT pk_dim_product PRIMARY KEY NONCLUSTERED (product_key) NOT ENFORCED,
    CONSTRAINT uq_dim_product_code UNIQUE NONCLUSTERED (stock_code) NOT ENFORCED)
WITH (DISTRIBUTION = REPLICATE, CLUSTERED INDEX (product_key));

CREATE TABLE dw.dim_customer (
    customer_key INT NOT NULL, customer_id VARCHAR(20) NOT NULL, first_order_date DATE NULL,
    last_order_date DATE NULL, country VARCHAR(60) NOT NULL,
    CONSTRAINT pk_dim_customer PRIMARY KEY NONCLUSTERED (customer_key) NOT ENFORCED,
    CONSTRAINT uq_dim_customer_id UNIQUE NONCLUSTERED (customer_id) NOT ENFORCED)
WITH (DISTRIBUTION = REPLICATE, CLUSTERED INDEX (customer_key));

CREATE TABLE dw.dim_store (
    store_key INT NOT NULL, store_code VARCHAR(10) NOT NULL, store_name VARCHAR(100) NOT NULL,
    country VARCHAR(60) NOT NULL, country_code CHAR(2) NOT NULL, region VARCHAR(40) NOT NULL,
    sub_region VARCHAR(40) NOT NULL, channel VARCHAR(20) NOT NULL,
    CONSTRAINT pk_dim_store PRIMARY KEY NONCLUSTERED (store_key) NOT ENFORCED,
    CONSTRAINT uq_dim_store_code UNIQUE NONCLUSTERED (store_code) NOT ENFORCED)
WITH (DISTRIBUTION = REPLICATE, CLUSTERED INDEX (store_key));

-- ------------------------------------------------------------------ fact
-- Foreign keys are documented but not enforced (Synapse dedicated pools do not enforce constraints);
-- integrity is validated by ops.usp_run_dq_checks.
CREATE TABLE dw.fact_sales (
    sales_key BIGINT NOT NULL, invoice_no VARCHAR(20) NOT NULL, invoice_line_no INT NOT NULL,
    date_key INT NOT NULL, invoice_ts DATETIME2(0) NOT NULL,
    product_key INT NOT NULL, customer_key INT NOT NULL, store_key INT NOT NULL,
    quantity INT NOT NULL, unit_price DECIMAL(12,2) NOT NULL, line_amount DECIMAL(14,2) NOT NULL,
    is_cancellation BIT NOT NULL,
    CONSTRAINT pk_fact_sales PRIMARY KEY NONCLUSTERED (sales_key) NOT ENFORCED)
WITH (DISTRIBUTION = ROUND_ROBIN, CLUSTERED INDEX (date_key, sales_key));
GO

CREATE STATISTICS st_fact_product  ON dw.fact_sales (product_key);
CREATE STATISTICS st_fact_customer ON dw.fact_sales (customer_key);
CREATE STATISTICS st_fact_store    ON dw.fact_sales (store_key);
GO

-- ------------------------------------------------------------------ ops tables
CREATE TABLE ops.load_log (
    load_id BIGINT IDENTITY(1,1) NOT NULL, table_name VARCHAR(100) NOT NULL, rows_loaded BIGINT NULL,
    started_at DATETIME2(0) NOT NULL, finished_at DATETIME2(0) NULL, [status] VARCHAR(20) NOT NULL)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
CREATE TABLE ops.dq_results (
    run_id BIGINT NOT NULL, run_ts DATETIME2(0) NOT NULL, check_name VARCHAR(200) NOT NULL,
    severity VARCHAR(10) NOT NULL, [status] VARCHAR(10) NOT NULL, violations BIGINT NOT NULL, detail VARCHAR(500) NULL)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

-- ------------------------------------------------------------------ analyst-friendly views
CREATE VIEW dw.vw_sales AS
SELECT f.sales_key, f.invoice_no, f.invoice_ts, d.full_date, d.year_month, d.day_name,
       p.stock_code, p.[description], p.product_type, c.customer_id, s.store_name, s.region,
       f.quantity, f.unit_price, f.line_amount, f.is_cancellation
FROM dw.fact_sales f
JOIN dw.dim_date d ON d.date_key = f.date_key
JOIN dw.dim_product p ON p.product_key = f.product_key
JOIN dw.dim_customer c ON c.customer_key = f.customer_key
JOIN dw.dim_store s ON s.store_key = f.store_key;
GO
