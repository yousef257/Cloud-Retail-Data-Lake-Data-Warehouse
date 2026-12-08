-- ============================================================================
-- Load curated Parquet from ADLS Gen2 into the dedicated pool (COPY INTO -> staging -> dw)
-- Authentication: workspace managed identity (needs Storage Blob Data Reader on the account).
-- Replace <storage_account>.
-- ============================================================================
CREATE PROCEDURE ops.usp_load_dw
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @t DATETIME2(0), @n BIGINT;

    -- ---- 1. land the curated Parquet in staging
    TRUNCATE TABLE stg.dim_date;     TRUNCATE TABLE stg.dim_product;  TRUNCATE TABLE stg.dim_customer;
    TRUNCATE TABLE stg.dim_store;    TRUNCATE TABLE stg.fact_sales;

    COPY INTO stg.dim_date     FROM 'https://<storage_account>.dfs.core.windows.net/curated/dim_date/*.parquet'
        WITH (FILE_TYPE = 'PARQUET', CREDENTIAL = (IDENTITY = 'Managed Identity'), AUTO_CREATE_TABLE = 'OFF');
    COPY INTO stg.dim_product  FROM 'https://<storage_account>.dfs.core.windows.net/curated/dim_product/*.parquet'
        WITH (FILE_TYPE = 'PARQUET', CREDENTIAL = (IDENTITY = 'Managed Identity'), AUTO_CREATE_TABLE = 'OFF');
    COPY INTO stg.dim_customer FROM 'https://<storage_account>.dfs.core.windows.net/curated/dim_customer/*.parquet'
        WITH (FILE_TYPE = 'PARQUET', CREDENTIAL = (IDENTITY = 'Managed Identity'), AUTO_CREATE_TABLE = 'OFF');
    COPY INTO stg.dim_store    FROM 'https://<storage_account>.dfs.core.windows.net/curated/dim_store/*.parquet'
        WITH (FILE_TYPE = 'PARQUET', CREDENTIAL = (IDENTITY = 'Managed Identity'), AUTO_CREATE_TABLE = 'OFF');
    COPY INTO stg.fact_sales   FROM 'https://<storage_account>.dfs.core.windows.net/curated/fact_sales/*.parquet'
        WITH (FILE_TYPE = 'PARQUET', CREDENTIAL = (IDENTITY = 'Managed Identity'), AUTO_CREATE_TABLE = 'OFF');

    -- ---- 2. full refresh of the dw tables (dimensions first, fact last)
    SET @t = SYSUTCDATETIME();
    TRUNCATE TABLE dw.dim_date;
    INSERT INTO dw.dim_date SELECT * FROM stg.dim_date;
    SELECT @n = COUNT_BIG(*) FROM dw.dim_date;
    INSERT INTO ops.load_log (table_name, rows_loaded, started_at, finished_at, [status]) VALUES ('dw.dim_date', @n, @t, SYSUTCDATETIME(), 'SUCCESS');

    SET @t = SYSUTCDATETIME();
    TRUNCATE TABLE dw.dim_product;
    INSERT INTO dw.dim_product SELECT * FROM stg.dim_product;
    SELECT @n = COUNT_BIG(*) FROM dw.dim_product;
    INSERT INTO ops.load_log (table_name, rows_loaded, started_at, finished_at, [status]) VALUES ('dw.dim_product', @n, @t, SYSUTCDATETIME(), 'SUCCESS');

    SET @t = SYSUTCDATETIME();
    TRUNCATE TABLE dw.dim_customer;
    INSERT INTO dw.dim_customer SELECT * FROM stg.dim_customer;
    SELECT @n = COUNT_BIG(*) FROM dw.dim_customer;
    INSERT INTO ops.load_log (table_name, rows_loaded, started_at, finished_at, [status]) VALUES ('dw.dim_customer', @n, @t, SYSUTCDATETIME(), 'SUCCESS');

    SET @t = SYSUTCDATETIME();
    TRUNCATE TABLE dw.dim_store;
    INSERT INTO dw.dim_store SELECT * FROM stg.dim_store;
    SELECT @n = COUNT_BIG(*) FROM dw.dim_store;
    INSERT INTO ops.load_log (table_name, rows_loaded, started_at, finished_at, [status]) VALUES ('dw.dim_store', @n, @t, SYSUTCDATETIME(), 'SUCCESS');

    SET @t = SYSUTCDATETIME();
    TRUNCATE TABLE dw.fact_sales;
    INSERT INTO dw.fact_sales SELECT * FROM stg.fact_sales;
    SELECT @n = COUNT_BIG(*) FROM dw.fact_sales;
    INSERT INTO ops.load_log (table_name, rows_loaded, started_at, finished_at, [status]) VALUES ('dw.fact_sales', @n, @t, SYSUTCDATETIME(), 'SUCCESS');

    -- ---- 3. refresh statistics (created once in 01_create_schema_tables.sql)
    UPDATE STATISTICS dw.fact_sales;
END;
GO
-- EXEC ops.usp_load_dw;
