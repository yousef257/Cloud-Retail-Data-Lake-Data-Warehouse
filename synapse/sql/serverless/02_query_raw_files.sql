-- ============================================================================
-- Ad-hoc exploration of lake files with OPENROWSET (serverless SQL)
-- ============================================================================
USE retail_lake;
GO

-- A. RAW CSV (all ingest partitions) with explicit schema; filepath() exposes the folder pattern
SELECT TOP 100 r.*, r.filepath(1) AS ingest_date, r.filepath(2) AS file_name
FROM OPENROWSET(
        BULK 'online_retail/ingest_date=*/*.csv',
        DATA_SOURCE = 'ds_raw', FORMAT = 'CSV', PARSER_VERSION = '2.0', FIRSTROW = 2)
WITH (
    invoice_no   VARCHAR(20)    COLLATE Latin1_General_100_BIN2_UTF8,
    stock_code   VARCHAR(30)    COLLATE Latin1_General_100_BIN2_UTF8,
    description  VARCHAR(400)   COLLATE Latin1_General_100_BIN2_UTF8,
    quantity     INT,
    invoice_ts   DATETIME2(0),
    price        DECIMAL(12,2),
    customer_id  VARCHAR(20)    COLLATE Latin1_General_100_BIN2_UTF8,
    country      VARCHAR(60)    COLLATE Latin1_General_100_BIN2_UTF8
) AS r;

-- B. Quick profiling directly on raw CSV: rows per file
SELECT r.filepath(2) AS file_name, COUNT_BIG(*) AS row_count
FROM OPENROWSET(BULK 'online_retail/ingest_date=*/*.csv', DATA_SOURCE = 'ds_raw',
                FORMAT = 'CSV', PARSER_VERSION = '2.0', FIRSTROW = 2)
WITH (invoice_no VARCHAR(20)) AS r
GROUP BY r.filepath(2);

-- C. RAW JSON reference file (one document per file -> read as a single column, parse with OPENJSON)
SELECT j.country, j.country_code, j.region, j.sub_region
FROM OPENROWSET(BULK 'reference/country_region.json', DATA_SOURCE = 'ds_raw',
                FORMAT = 'CSV', FIELDTERMINATOR = '0x0b', FIELDQUOTE = '0x0b', ROWTERMINATOR = '0x0b')
     WITH (doc NVARCHAR(MAX)) AS raw_doc
CROSS APPLY OPENJSON(raw_doc.doc)
     WITH (country NVARCHAR(60), country_code CHAR(2), region NVARCHAR(40), sub_region NVARCHAR(40)) AS j;

-- D. PROCESSED Parquet, partition elimination via filepath()
SELECT r.filepath(1) AS invoice_year, r.filepath(2) AS invoice_month, COUNT_BIG(*) AS row_count,
       SUM(CAST(quantity AS DECIMAL(18,2)) * unit_price) AS net_amount
FROM OPENROWSET(BULK 'online_retail_clean/invoice_year=*/invoice_month=*/*.parquet',
                DATA_SOURCE = 'ds_processed', FORMAT = 'PARQUET') AS r
WHERE r.filepath(1) = '2011'
GROUP BY r.filepath(1), r.filepath(2)
ORDER BY 2;

-- E. Rejected (quarantined) rows by reason
SELECT reject_reason, COUNT_BIG(*) AS row_count
FROM OPENROWSET(BULK '_rejected/*.parquet', DATA_SOURCE = 'ds_processed', FORMAT = 'PARQUET') AS r
GROUP BY reject_reason ORDER BY row_count DESC;

-- F. CURATED fact + dimension join straight from Parquet
SELECT TOP 20 d.year_month, s.region, SUM(f.line_amount) AS net_revenue
FROM OPENROWSET(BULK 'fact_sales/*.parquet', DATA_SOURCE = 'ds_curated', FORMAT = 'PARQUET') AS f
JOIN OPENROWSET(BULK 'dim_date/*.parquet',  DATA_SOURCE = 'ds_curated', FORMAT = 'PARQUET') AS d ON d.date_key = f.date_key
JOIN OPENROWSET(BULK 'dim_store/*.parquet', DATA_SOURCE = 'ds_curated', FORMAT = 'PARQUET') AS s ON s.store_key = f.store_key
GROUP BY d.year_month, s.region
ORDER BY d.year_month, net_revenue DESC;
