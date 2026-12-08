-- ============================================================================
-- Synapse SERVERLESS SQL pool - one-time setup
-- Run in the "master" database for step 1, then in retail_lake for the rest.
-- Replace <storage_account> with your ADLS Gen2 account name.
-- ============================================================================

-- 1. (master) create the logical database that will hold external objects
-- CREATE DATABASE retail_lake COLLATE Latin1_General_100_BIN2_UTF8;
-- GO
-- USE retail_lake;

-- Latin1_General_100_BIN2_UTF8 is required for efficient Parquet predicate pushdown on strings.

-- 2. master key + credential that uses the Synapse workspace managed identity
IF NOT EXISTS (SELECT 1 FROM sys.symmetric_keys WHERE name = '##MS_DatabaseMasterKey##')
    CREATE MASTER KEY ENCRYPTION BY PASSWORD = '<generate-a-strong-password>';
GO
IF NOT EXISTS (SELECT 1 FROM sys.database_scoped_credentials WHERE name = 'cred_workspace_msi')
    CREATE DATABASE SCOPED CREDENTIAL cred_workspace_msi WITH IDENTITY = 'Managed Identity';
GO

-- 3. one external data source per lake zone
CREATE EXTERNAL DATA SOURCE ds_raw       WITH (LOCATION = 'https://<storage_account>.dfs.core.windows.net/raw',       CREDENTIAL = cred_workspace_msi);
CREATE EXTERNAL DATA SOURCE ds_processed WITH (LOCATION = 'https://<storage_account>.dfs.core.windows.net/processed', CREDENTIAL = cred_workspace_msi);
CREATE EXTERNAL DATA SOURCE ds_curated   WITH (LOCATION = 'https://<storage_account>.dfs.core.windows.net/curated',   CREDENTIAL = cred_workspace_msi);
GO

-- 4. file formats
CREATE EXTERNAL FILE FORMAT ff_parquet WITH (FORMAT_TYPE = PARQUET, DATA_COMPRESSION = 'org.apache.hadoop.io.compress.SnappyCodec');
CREATE EXTERNAL FILE FORMAT ff_csv_header WITH (
    FORMAT_TYPE = DELIMITEDTEXT,
    FORMAT_OPTIONS (FIELD_TERMINATOR = ',', STRING_DELIMITER = '"', FIRST_ROW = 2, USE_TYPE_DEFAULT = FALSE, PARSER_VERSION = '2.0'));
GO

-- 5. schemas
CREATE SCHEMA lake;      -- external tables over the lake
GO
CREATE SCHEMA semantic;  -- business-friendly views
GO
