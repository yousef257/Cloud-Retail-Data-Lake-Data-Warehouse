-- ============================================================================
-- Warehouse data-quality checks. Results go to ops.dq_results; the procedure THROWS when an
-- ERROR-severity check fails so the Synapse pipeline run is marked as failed.
-- ============================================================================
CREATE PROCEDURE ops.usp_run_dq_checks
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @run BIGINT = CAST(FORMAT(SYSUTCDATETIME(), 'yyyyMMddHHmmss') AS BIGINT);
    DECLARE @ts DATETIME2(0) = SYSUTCDATETIME();

    DECLARE @checks TABLE (check_name VARCHAR(200), severity VARCHAR(10), violations BIGINT, detail VARCHAR(500));

    -- completeness: staging vs warehouse
    INSERT @checks SELECT 'row count stg.fact_sales = dw.fact_sales', 'ERROR',
        ABS((SELECT COUNT_BIG(*) FROM stg.fact_sales) - (SELECT COUNT_BIG(*) FROM dw.fact_sales)), NULL;
    INSERT @checks SELECT 'dw.fact_sales not empty', 'ERROR',
        CASE WHEN EXISTS (SELECT 1 FROM dw.fact_sales) THEN 0 ELSE 1 END, NULL;

    -- uniqueness
    INSERT @checks SELECT 'unique fact_sales.sales_key', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT sales_key FROM dw.fact_sales GROUP BY sales_key HAVING COUNT(*) > 1) x;
    INSERT @checks SELECT 'unique fact grain (invoice_no, invoice_line_no)', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT invoice_no, invoice_line_no FROM dw.fact_sales GROUP BY invoice_no, invoice_line_no HAVING COUNT(*) > 1) x;
    INSERT @checks SELECT 'unique dim_product.stock_code', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT stock_code FROM dw.dim_product GROUP BY stock_code HAVING COUNT(*) > 1) x;
    INSERT @checks SELECT 'unique dim_customer.customer_id', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT customer_id FROM dw.dim_customer GROUP BY customer_id HAVING COUNT(*) > 1) x;
    INSERT @checks SELECT 'unique dim_store.store_code', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT store_code FROM dw.dim_store GROUP BY store_code HAVING COUNT(*) > 1) x;
    INSERT @checks SELECT 'unique dim_date.date_key', 'ERROR', COUNT_BIG(*), NULL
        FROM (SELECT date_key FROM dw.dim_date GROUP BY date_key HAVING COUNT(*) > 1) x;

    -- referential integrity (FKs are not enforced by the engine)
    INSERT @checks SELECT 'orphans fact.product_key', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales f LEFT JOIN dw.dim_product d ON d.product_key = f.product_key WHERE d.product_key IS NULL;
    INSERT @checks SELECT 'orphans fact.customer_key', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales f LEFT JOIN dw.dim_customer d ON d.customer_key = f.customer_key WHERE d.customer_key IS NULL;
    INSERT @checks SELECT 'orphans fact.store_key', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales f LEFT JOIN dw.dim_store d ON d.store_key = f.store_key WHERE d.store_key IS NULL;
    INSERT @checks SELECT 'orphans fact.date_key', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales f LEFT JOIN dw.dim_date d ON d.date_key = f.date_key WHERE d.date_key IS NULL;

    -- validity
    INSERT @checks SELECT 'unit_price > 0', 'ERROR', COUNT_BIG(*), NULL FROM dw.fact_sales WHERE unit_price <= 0;
    INSERT @checks SELECT 'sales qty > 0 / cancellations qty < 0', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales WHERE (is_cancellation = 0 AND quantity <= 0) OR (is_cancellation = 1 AND quantity >= 0);
    INSERT @checks SELECT 'line_amount = quantity * unit_price', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales WHERE ABS(line_amount - ROUND(quantity * unit_price, 2)) > 0.005;
    INSERT @checks SELECT 'fact date within dim_date range', 'ERROR', COUNT_BIG(*), NULL
        FROM dw.fact_sales WHERE date_key NOT BETWEEN (SELECT MIN(date_key) FROM dw.dim_date) AND (SELECT MAX(date_key) FROM dw.dim_date);

    -- warnings (informational)
    INSERT @checks SELECT 'share of guest rows above 30%', 'WARN',
        CASE WHEN 1.0 * SUM(CASE WHEN customer_key = -1 THEN 1 ELSE 0 END) / NULLIF(COUNT_BIG(*), 0) > 0.30 THEN 1 ELSE 0 END,
        'guest share = ' + CAST(CAST(100.0 * SUM(CASE WHEN customer_key = -1 THEN 1 ELSE 0 END) / NULLIF(COUNT_BIG(*), 0) AS DECIMAL(5,2)) AS VARCHAR(10)) + '%'
        FROM dw.fact_sales;

    INSERT ops.dq_results (run_id, run_ts, check_name, severity, [status], violations, detail)
    SELECT @run, @ts, check_name, severity,
           CASE WHEN violations = 0 THEN 'PASS' WHEN severity = 'ERROR' THEN 'FAIL' ELSE 'WARN' END,
           violations, detail
    FROM @checks;

    IF EXISTS (SELECT 1 FROM @checks WHERE severity = 'ERROR' AND violations > 0)
        THROW 50001, 'Data quality ERROR checks failed - see ops.dq_results', 1;
END;
GO
-- EXEC ops.usp_run_dq_checks;
-- SELECT * FROM ops.dq_results ORDER BY run_id DESC, status;
