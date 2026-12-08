# Complete Project Guide: Cloud Retail Data Lake & Data Warehouse Platform

> **Scope:** This document explains the entire project from first principles—starting with the business problem and dataset anatomy, walking through every folder, script, SQL module, Spark notebook, security rule, LITE-mode adaptation, verified analytical outputs, localhost dashboard, PowerPoint deck, and recommended future enhancements.

---

## Table of Contents
1. [Project Idea & Business Context](#1-project-idea--business-context)
2. [Source Dataset Anatomy (`UCI Online Retail II`)](#2-source-dataset-anatomy-uci-online-retail-ii)
3. [Organized Repository Layout & File-by-File Walkthrough](#3-organized-repository-layout--file-by-file-walkthrough)
4. [Target Azure Cloud Architecture & Infrastructure](#4-target-azure-cloud-architecture--infrastructure)
5. [Data Ingestion Pipeline (`ingestion/`)](#5-data-ingestion-pipeline-ingestion)
6. [Lakehouse Zone Design & Transformation Logic](#6-lakehouse-zone-design--transformation-logic)
7. [Dimensional Modeling (Star Schema)](#7-dimensional-modeling-star-schema)
8. [Serving Layers: Synapse Serverless SQL vs. Dedicated SQL Pool](#8-serving-layers-synapse-serverless-sql-vs-dedicated-sql-pool)
9. [Data Quality Engineering & Reconciliation](#9-data-quality-engineering--reconciliation)
10. [Security, Governance & Cost Optimization](#10-security-governance--cost-optimization)
11. [Cloud Constraint & LITE Mode Execution (`lite/`)](#11-cloud-constraint--lite-mode-execution-lite)
12. [Local Validation & Verified Business Insights](#12-local-validation--verified-business-insights)
13. [Interactive Localhost Dashboard & English Presentation](#13-interactive-localhost-dashboard--english-presentation)
14. [Known Limitations & Recommended Enhancements](#14-known-limitations--recommended-enhancements)

---

## 1. Project Idea & Business Context

### 1.1 Why This Platform Exists
Online retail businesses generate hundreds of thousands of raw invoice line records containing mixed operational artifacts: duplicate overlapping exports, cancelled orders, bad-debt adjustments, free sample shipments, postage fees, missing guest customer IDs, and inconsistent text casing. Raw Excel workbooks cannot be queried reliably by BI tools, lack access control, and provide zero auditability.

The **Cloud Retail Data Lake & Data Warehouse Platform** solves this by implementing a governed, multi-zone **Medallion Lakehouse + Star Schema Data Warehouse** on **Microsoft Azure**:
1. **Land raw data immutably** in Azure Data Lake Storage Gen2 (`raw` container) partitioned by ingestion date.
2. **Standardize, deduplicate, and quarantine bad records** into columnar Snappy Parquet (`processed` container) partitioned by `invoice_year` and `invoice_month`.
3. **Model business facts and dimensions** into an analytics-ready Star Schema (`curated` container).
4. **Serve data through two SQL interfaces**:
   - **Ad-hoc Lake SQL** (Synapse Serverless SQL external tables & semantic views over Parquet).
   - **Enterprise BI Warehouse** (Synapse Dedicated SQL Pool with staging, warehouse, and operational audit schemas).
5. **Enforce automated Data Quality (DQ) gates** at both the Spark/Lake stage and the Warehouse SQL stage—failing the pipeline automatically on `ERROR`-severity violations.
6. **Protect sensitive data** using Microsoft Entra ID groups, Azure RBAC, folder-level POSIX ACLs, SQL roles, and Dynamic Data Masking.
7. **Provide a zero-Synapse fallback (`LITE mode`)** using **ADLS Gen2 + Python + DuckDB** when cloud subscription quotas/policies block Synapse workspace creation (such as **Azure for Students**).

---

## 2. Source Dataset Anatomy (`UCI Online Retail II`)

- **Source:** UCI Machine Learning Repository — *Online Retail II* (UK-based non-store online giftware retailer).
- **Format:** Excel workbook (`online_retail_II.xlsx`) containing two sheets:
  - `Year 2009-2010`
  - `Year 2010-2011`
- **Raw Volume:** **1,067,371** invoice line rows.
- **Date Range:** `2009-12-01 07:45:00` through `2011-12-09 12:50:00` (25 calendar months; December 2011 is partial through Dec 9).
- **Geographic Spread:** **43 countries** (plus `"Unspecified"`).
- **Raw Columns (8):**
  1. `Invoice` — 6-digit transaction identifier; `C` prefix denotes a cancellation/return; `A` prefix denotes an accounting bad-debt adjustment.
  2. `StockCode` — Item/SKU code (mostly 5 digits + up to 3 trailing letters, plus non-merchandise codes such as `POST`, `DOT`, `BANK CHARGES`, `AMAZONFEE`, `D`, `GIFT_*`).
  3. `Description` — Free-text item description (inconsistent casing/whitespace in raw data).
  4. `Quantity` — Units per line (positive for sales, negative for cancellations).
  5. `InvoiceDate` — Timestamp of the invoice line.
  6. `Price` — Unit price in GBP (£).
  7. `Customer ID` — Numeric customer identifier (often formatted with `.0` in Excel exports; missing on ~22.1% of lines for guest checkouts).
  8. `Country` — Customer/order country.

---

## 3. Organized Repository Layout & File-by-File Walkthrough

All 55 original files from the archive were preserved without deleting anything important, alongside the newly added `dashboard/`, `presentation/`, and documentation/launcher files:

```text
retail-data-platform/
├── README.md                          # Project overview, deployment order & deliverable links
├── requirements.txt                   # Core Python + Azure SDK dependencies
├── .gitignore                         # Ignores cache, temp DBs, local artifacts
├── start_dashboard.ps1                # One-click PowerShell launcher for localhost:8501
├── start_dashboard.bat                # One-click Windows CMD launcher for localhost:8501
│
├── dashboard/                         # Interactive Localhost Analytics & DQ Web App
│   ├── app.py                         # 5-tab Streamlit + Plotly interactive application
│   ├── data_loader.py                 # Cached loader for sample_output/, docs/, reference/
│   └── requirements_dashboard.txt     # Dashboard packages (streamlit, plotly, pandas)
│
├── presentation/                      # English PowerPoint Presentation
│   ├── build_presentation.py          # Reproducible generator (matplotlib + python-pptx)
│   ├── charts/                        # 300-DPI PNG charts built from verified outputs
│   └── Cloud_Retail_Data_Platform_Presentation.pptx
│
├── docs/                              # Technical & Project Documentation
│   ├── COMPLETE_PROJECT_GUIDE.md      # This comprehensive end-to-end guide
│   ├── architecture.md                # Architecture spec + Cloud Shell LITE evidence
│   ├── architecture.png               # Visual system diagram (generated by tools/draw_architecture.py)
│   ├── data_dictionary.md             # Column-level Star Schema dictionary
│   └── data_quality_report.md         # Full 30-check DQ audit report
│
├── infra/                             # Azure Infrastructure & Security Automation (Bash + az CLI)
│   ├── config.env                     # Central environment config (region, account names, switches)
│   ├── 01_provision.sh                # Creates RG, ADLS Gen2 HNS, containers, Synapse WS, Spark & SQL pools
│   ├── 02_security.sh                 # Creates Entra ID groups, assigns Storage RBAC & POSIX ACLs
│   └── deploy_all.sh                  # Orchestrates full end-to-end provisioning, ingestion & deployment
│
├── ingestion/                         # Source Extraction & Lake Upload
│   ├── prepare_source.py              # Converts online_retail_II.xlsx -> CSVs per sheet
│   ├── upload_to_lake.py              # Uploads CSVs (ingest_date=YYYY-MM-DD) & reference JSON via Python SDK
│   └── upload_to_lake.sh              # Equivalent Azure CLI upload script (--auth-mode login)
│
├── reference/
│   └── country_region.json            # Lookup table mapping 43 countries -> ISO-2, region, sub_region
│
├── synapse/                           # Target Azure Synapse Analytics Artifacts
│   ├── notebooks/
│   │   ├── 01_raw_to_processed.py / .ipynb      # PySpark cleansing, overlap removal, quarantine
│   │   ├── 02_processed_to_curated.py / .ipynb  # PySpark Star Schema construction
│   │   └── 03_data_quality.py / .ipynb          # PySpark 30-check DQ gate & fail-on-ERROR
│   ├── pipelines/
│   │   └── pl_retail_lake_to_dw.json            # Synapse pipeline chaining notebooks -> SQL procs
│   ├── sql/serverless/
│   │   ├── 01_setup.sql               # Database retail_lake, schemas (lake, semantic), MSI credential, data sources
│   │   ├── 02_query_raw_files.sql     # Ad-hoc OPENROWSET queries over raw CSV, JSON & partitioned Parquet
│   │   ├── 03_external_tables.sql     # External tables over curated Parquet + CETAS monthly aggregate
│   │   └── 04_views.sql               # Business semantic views (vw_sales_detail, vw_monthly_revenue, etc.)
│   └── sql/dedicated/
│       ├── 01_create_schema_tables.sql # stg (HEAP/ROUND_ROBIN), dw (REPLICATE dims + B-tree fact), ops, vw_sales
│       ├── 02_load_copy_into.sql      # ops.usp_load_dw: COPY INTO staging -> full refresh dw -> ops.load_log
│       ├── 03_dq_checks.sql           # ops.usp_run_dq_checks: warehouse DQ validation & THROW on error
│       └── 04_security.sql            # SQL roles (role_analyst, role_engineer), DENY stg/ops, Dynamic Masking
│
├── lite/                              # LITE Mode (No Synapse Required — Azure for Students Execution)
│   ├── README_LITE.md                 # LITE mode guide & parity comparison
│   ├── requirements_lite.txt          # pandas, numpy, pyarrow, duckdb, pymssql, azure-*
│   ├── 00_probe_services.sh           # Probes allowed Azure regions for SQL Server / PostgreSQL availability
│   ├── lake_store.py                  # ADLS Gen2 wrapper (AdlsStore + Snappy put_parquet helper)
│   ├── 01_run_lake_pipeline.py        # Runs verified cleaning/Star Schema/DQ on ADLS Gen2 -> Parquet
│   ├── 02_sql_layer_duckdb.py         # Builds DuckDB lake.*, dw.*, semantic.* views + 9 DW checks + uploads .duckdb
│   └── 03_load_azure_sql.py           # Optional loader from curated Parquet into Azure SQL Database
│
├── local_validation/                  # Offline Full-Dataset Validator (pandas + SQLite)
│   ├── run_pipeline.py                # Verified reference logic executed on all 1,067,371 rows
│   ├── sqlite_star_schema.sql         # Local SQLite DDL mirroring Dedicated SQL Pool
│   ├── sample_queries.sql             # 6 analytical SQL queries (revenue, stores, products, returns, VIPs)
│   ├── make_reports.py                # Generates docs/data_quality_report.md & docs/data_dictionary.md
│   └── sample_output/                 # Verified outputs: summary.json, 6 query CSVs, 4 dims, 1000-row fact preview
│
└── tools/                             # Build & Diagram Helpers
    ├── build_notebooks.py             # Converts synapse/notebooks/*.py (# %%) -> .ipynb
    ├── make_synapse_artifacts.py      # Wraps notebooks & pipeline JSON for `az synapse create --file`
    └── draw_architecture.py           # Generates docs/architecture.png via matplotlib
```

---

## 4. Target Azure Cloud Architecture & Infrastructure

The target infrastructure is provisioned idempotently by `infra/01_provision.sh` using configuration from `infra/config.env`:

1. **Resource Provider Registration:** Registers `Microsoft.Storage`, `Microsoft.Synapse`, `Microsoft.Sql`, and `Microsoft.Insights`.
2. **Resource Group:** Reuses an existing group (common in student subscriptions) or creates one in `$LOCATION`.
3. **ADLS Gen2 Storage Account (`StorageV2`, `Standard_LRS`, `--hns true`):**
   - Hierarchical Namespace (`HNS`) is mandatory for true directory operations and POSIX ACLs.
   - Security defaults enforced at creation: `--min-tls-version TLS1_2`, `--allow-blob-public-access false`, `--https-only true`, and 7-day soft delete for blobs and containers.
   - Four containers (filesystems) created: `raw`, `processed`, `curated`, `synapse`.
4. **Synapse Workspace (`az synapse workspace create`):**
   - Linked to the ADLS Gen2 `synapse` filesystem.
   - Firewall rules added for the developer's `CLIENT_IP` and `AllowAllWindowsAzureIps` (`0.0.0.0`) for Cloud Shell and pipeline execution.
5. **Synapse Spark Pool (`sparksmall`):**
   - Spark 3.4, `3 x Small` nodes, **auto-pause enabled after 15 minutes** of inactivity.
6. **Synapse Dedicated SQL Pool (`dwretail`):**
   - Performance level `DW100c` (smallest MPP tier); paused automatically at the end of `deploy_all.sh` when `AUTO_PAUSE_POOL="yes"`.
7. **Workspace Managed Identity:**
   - Assigned `Storage Blob Data Contributor` on the storage account so Spark, `COPY INTO`, and Serverless SQL authenticate without keys or passwords.
8. **Orchestration (`synapse/pipelines/pl_retail_lake_to_dw.json`):**
   - Sequential pipeline with dependency gates (`Succeeded`):
     `nb_raw_to_processed` → `nb_processed_to_curated` → `nb_data_quality` → `sp_load_dw` (`ops.usp_load_dw`) → `sp_dw_data_quality` (`ops.usp_run_dq_checks`).

---

## 5. Data Ingestion Pipeline (`ingestion/`)

1. **`prepare_source.py`**: Uses `openpyxl` (`read_only=True`) to stream each worksheet of `online_retail_II.xlsx` into UTF-8 CSV files (`Year_2009-2010.csv` and `Year_2010-2011.csv`), formatting timestamps cleanly via `.isoformat(sep=" ")`.
2. **`upload_to_lake.py` / `upload_to_lake.sh`**:
   - Authenticates via `DefaultAzureCredential` (Python SDK) or `--auth-mode login` (`az storage fs file upload`).
   - Uploads CSVs into `raw/online_retail/ingest_date=YYYY-MM-DD/<filename>.csv` for immutable, date-stamped raw lineage.
   - Uploads `reference/country_region.json` into `raw/reference/country_region.json`.

---

## 6. Lakehouse Zone Design & Transformation Logic

Both `synapse/notebooks/01_raw_to_processed.py` (PySpark) and `local_validation/run_pipeline.py` (pandas) implement **identical deterministic transformation rules**:

### Step 1: Safe String Ingestion & Standardization
- Every column is read as `string` first (`PERMISSIVE` mode) so malformed rows are quarantined rather than crashing the job.
- String trimming, collapsing repeated whitespace in `Description`, upper-casing `StockCode` and `Description`, casting `Quantity` (`int64`), `Price` (`float64` rounded to 2 decimals), `InvoiceDate` (`timestamp`), and stripping trailing `.0` from Excel-exported `Customer ID`.
- Flag `is_cancellation = invoice_no.startswith("C")`.

### Step 2: Cross-File Overlap Removal
- Both sheets (`Year 2009-2010` and `Year 2010-2011`) overlap across `2010-12-01` to `2010-12-09`.
- Using `source_rank` (file order / year extracted from filename), an invoice appearing in multiple files is retained **only from the first file**.
- **Verified count:** **1,088 invoices / 22,523 duplicate rows** removed cleanly.

### Step 3: Quarantine Rules (`processed/_rejected`, First Matching Rule Wins)
| Priority | Rule Name | Condition | Verified Rows Quarantined |
|---:|---|---|---:|
| 1 | `MALFORMED_ROW` | Any mandatory field (`invoice_no`, `stock_code`, `quantity`, `invoice_ts`, `unit_price`, `country`) is null/uncastable | 0 |
| 2 | `INVOICE_ADJUSTMENT` | `invoice_no` starts with `A` (accounting bad-debt adjustments) | 6 |
| 3 | `NON_POSITIVE_PRICE` | `unit_price <= 0` (damaged stock, giveaways, manual zero-price entries) | 6,042 |
| 4 | `NON_POSITIVE_QTY_ON_SALE` | Non-cancellation invoice (`is_cancellation == False`) with `quantity <= 0` | 0 |
| 5 | `CANCEL_WITH_POSITIVE_QTY` | Cancellation invoice (`is_cancellation == True`) with `quantity > 0` | 1 |
| **Total** | | | **6,049** |

- **Cancellations (`C` invoices)** with valid positive prices and negative quantities are **intentionally preserved** (`is_cancellation = True`) so businesses can analyze net revenue vs. gross sales and regional return rates.

### Step 4: Deterministic Line Numbering & Partitioning
- `invoice_line_no` is generated via `ROW_NUMBER()` partitioned by `invoice_no` and ordered deterministically by `(invoice_ts, stock_code, description, quantity, unit_price)`.
- `processed/online_retail_clean` is written as **Snappy Parquet partitioned by `invoice_year` and `invoice_month`**.
- Run statistics are saved to `processed/_metrics/run_metrics` for downstream reconciliation.

---

## 7. Dimensional Modeling (Star Schema)

Grain of `fact_sales`: **One invoice line** (**1,038,799 rows**).

### `dim_product` (4,759 rows)
- One row per unique `stock_code` with surrogate `product_key`.
- `description`: most frequent non-null description (ties broken alphabetically).
- `median_unit_price`: median selling price across transactions.
- `product_type` & `is_merchandise`: regex classification:
  - `^\d{5}[A-Z]{0,3}$` → `Merchandise` (**4,721 codes**, `is_merchandise = True`)
  - `GIFT_*` → `Gift Voucher` (7)
  - `POST`, `DOT`, `C2`, `CARRIAGE` → `Shipping` (3)
  - `BANK CHARGES`, `AMAZONFEE`, `CRUK` → `Fee` (3)
  - `ADJUST`, `ADJUST2`, `B` → `Adjustment` (2)
  - `D` → `Discount` (1), `S` → `Samples` (1), `M` → `Manual Entry` (1), `PADS` → `Other Non-Product` (1)
  - `TEST*` → `Test Record` (2), remaining catalogue codes (e.g. `DCGS*`) → `Other` (17).

### `dim_customer` (5,940 rows — SCD Type 1)
- **5,939 identified customers** + **1 Unknown/Guest member (`customer_key = -1`, `customer_id = "UNKNOWN"`, `country = "Unspecified"`)**.
- **Why `-1` instead of dropping nulls:** **229,326 lines (22.1% of rows, £2,713,333.59 net revenue)** are guest checkouts without a `Customer ID`. Mapping them to `-1` preserves 100% financial reconciliation while letting analysts segment Identified vs. Guest orders.
- Tracks `first_order_date`, `last_order_date`, and most frequent `country` (13 customers placed orders from multiple countries).

### `dim_store` (43 rows — Online Storefront Modeling)
- Because the dataset represents an online retailer without physical store IDs, each country is modeled as a virtual online storefront (`WEB-<ISO2>`, `Online Store - <Country>`, `channel = 'Online'`).
- Enriched from `reference/country_region.json` with `country_code`, `region` (Europe, Asia-Pacific, Americas, Middle East & Africa, Unspecified), and `sub_region`.

### `dim_date` (1,095 rows)
- Complete daily calendar from `2009-01-01` to `2011-12-31` (`date_key` as `yyyyMMdd` integer), including `year`, `quarter`, `month`, `month_name`, `year_month`, `week_of_year`, `day_of_month`, `day_of_week` (`1 = Monday`), `day_name`, and `is_weekend`.

### `fact_sales` (1,038,799 rows)
- Foreign keys to all 4 dimensions (`date_key`, `product_key`, `customer_key`, `store_key`), degenerate dimension `invoice_no`, `invoice_line_no`, `invoice_ts`, `quantity`, `unit_price`, `line_amount` (`ROUND(quantity * unit_price, 2)`), and `is_cancellation`.
- Written **unpartitioned** (~15 MB Parquet across 2 files) in `curated/fact_sales/` to avoid small-file overhead.

---

## 8. Serving Layers: Synapse Serverless SQL vs. Dedicated SQL Pool

### 8.1 Serverless SQL (`synapse/sql/serverless/`)
- **`01_setup.sql`**: Creates database `retail_lake`, schemas `lake` and `semantic`, a Managed Identity database-scoped credential, external data sources (`ds_raw`, `ds_processed`, `ds_curated`), and `ff_parquet` / `ff_csv` file formats.
- **`02_query_raw_files.sql`**: Demonstrates schema-on-read `OPENROWSET` over raw CSVs, multi-line JSON reference data, and partition-pruned `filepath(1)` / `filepath(2)` Parquet queries.
- **`03_external_tables.sql`**: Defines `lake.*` external tables over `curated/` Parquet files (zero data duplication) plus a **CETAS** (`CREATE EXTERNAL TABLE AS SELECT`) aggregate table `lake.agg_monthly_store_sales`.
- **`04_views.sql`**: Exposes 5 analyst-friendly semantic views: `semantic.vw_sales_detail`, `semantic.vw_monthly_revenue`, `semantic.vw_top_products`, `semantic.vw_customer_summary`, and `semantic.vw_dq_latest`.

### 8.2 Dedicated SQL Pool (`synapse/sql/dedicated/`)
- **`01_create_schema_tables.sql`**:
  - `stg.*`: `HEAP` + `ROUND_ROBIN` for high-speed parallel bulk ingestion.
  - `dw.*` dimensions: `DISTRIBUTION = REPLICATE` with `CLUSTERED INDEX` on PK so joins against `fact_sales` happen locally on every compute node with zero data movement.
  - `dw.fact_sales`: `DISTRIBUTION = ROUND_ROBIN` + `CLUSTERED INDEX (date_key, sales_key)`. *(Architectural sizing note: ~1M rows across 60 distributions averages ~17K rows/distribution, which is well below the ~60M threshold needed for effective Clustered Columnstore compression; migrating to `HASH(product_key)` + `CCI` is recommended once volume exceeds ~60M rows).*
  - `ops.load_log` & `ops.dq_results`: Operational audit tables.
  - `dw.vw_sales`: Pre-joined analytical view.
- **`02_load_copy_into.sql` (`ops.usp_load_dw`)**: Truncates `stg.*`, loads curated Parquet via `COPY INTO` with `CREDENTIAL = (IDENTITY = 'Managed Identity')`, refreshes `dw.*` dimensions then `fact_sales`, logs timings and row counts to `ops.load_log`, and runs `UPDATE STATISTICS dw.fact_sales`.

---

## 9. Data Quality Engineering & Reconciliation

Quality is enforced at **three independent checkpoints**:
1. **Quarantine Gate (`01_raw_to_processed`)**: Isolates invalid rows in `processed/_rejected/` with explicit `reject_reason` instead of silently dropping them.
2. **Lake DQ Suite (`03_data_quality` / `run_pipeline.py`)**: Executes **30 checks** across `processed` and `curated` zones, persisting results to `curated/_dq/dq_results`. Any `ERROR`-severity failure throws an exception and halts the pipeline.
   - **Verified Results:** **28 PASS**, **2 WARN** (`13 customers appearing in >1 country` and `83 invoices with >1 distinct timestamp`), **0 FAIL**.
   - **Exact Row Reconciliation:** `1,067,371 raw - 22,523 overlap - 6,049 quarantined = 1,038,799 processed = 1,038,799 fact_sales`.
   - **Exact Revenue Reconciliation:** `£19,057,002.61` in `processed` == `£19,057,002.61` in `fact_sales`.
3. **Warehouse DQ Gate (`ops.usp_run_dq_checks` / `02_sql_layer_duckdb.py`)**: Verifies staging-vs-DW row parity, PK/grain uniqueness, 0 orphan foreign keys, positive prices, sign rules, line math, and date bounds.

---

## 10. Security, Governance & Cost Optimization

| Control Layer | Implementation |
|---|---|
| **Identity & Authentication** | Microsoft Entra ID security groups (`sg-retail-engineers`, `sg-retail-analysts`); Workspace Managed Identity & `--auth-mode login` (zero storage keys in code) |
| **Storage RBAC** | Engineers: `Storage Blob Data Contributor`; Analysts: **no account-wide role** (prevents bypassing folder permissions) |
| **ADLS Gen2 POSIX ACLs** | `raw/` & `processed/`: engineers `rwx` only; `curated/`: engineers `rwx`, analysts `r-x` with identical `default:` ACLs for automatic inheritance |
| **Synapse & SQL Roles** | `role_analyst`: `SELECT` on `dw` only, explicit `DENY` on `stg` & `ops`; `role_engineer`: bulk load & `EXECUTE` on `ops` |
| **Dynamic Data Masking** | `dw.dim_customer.customer_id` masked via `partial(1, "XXXX", 0)` for analysts; `GRANT UNMASK TO role_engineer` |
| **Network & Platform** | Public blob access disabled, HTTPS only, TLS 1.2 minimum, 7-day blob/container soft delete |
| **Cost Controls** | Spark 15-min auto-pause, `DW100c` auto-pause after deployment, Serverless Parquet + partition pruning, `Standard_LRS` |

---

## 11. Cloud Constraint & LITE Mode Execution (`lite/`)

### Why Synapse Was Not Provisioned
The **Azure for Students** subscription restricted deployments to 5 European regions, all of which blocked Synapse workspace creation:
- `switzerlandnorth` & `polandcentral`: `SqlServerRegionDoesNotAllowProvisioning`
- `italynorth` & `spaincentral`: Synapse not enabled for subscription (support ticket required)
- `denmarkeast`: Synapse unavailable in region

### How LITE Mode Preserved Full Parity
Instead of abandoning the cloud lake, the project kept **real ADLS Gen2** (`stretail263205` in resource group `R5DMT`) with full Entra ID RBAC and POSIX ACLs, and executed the exact same logic in **LITE mode**:
- `lite/00_probe_services.sh`: Probes allowed regions for Azure SQL & PostgreSQL availability.
- `lite/01_run_lake_pipeline.py`: Uses `lite/lake_store.py` (`AdlsStore`) to download `raw/` from ADLS Gen2, run the verified `run_pipeline.py` transformations, and upload Snappy Parquet back to `processed/` and `curated/` (`DONE: processed 1,038,799 rows; fact_sales 1,038,799 rows; 28 checks passed`).
- `lite/02_sql_layer_duckdb.py`: Builds DuckDB schemas `lake.*` (external-table views), `dw.*` (materialized tables), and `semantic.*` (analytical views), passes **9/9 warehouse DQ checks (0 violations)**, and uploads `curated/_warehouse/retail_dw.duckdb` back to ADLS Gen2.
- `lite/03_load_azure_sql.py`: Optional script to load the curated Parquet tables into Azure SQL Database via `pymssql`.

---

## 12. Local Validation & Verified Business Insights

Executed on all **1,067,371** rows via `local_validation/run_pipeline.py` and `local_validation/sample_queries.sql`:

- **Total Net Revenue (25 Months):** **£19,057,002.61 GBP** across **48,367 distinct invoices** (44,870 identified + 3,497 guest).
- **Strong Q4 Seasonality:** November is the highest month in both years — **Nov 2010: £1,422,654.64 (3,323 invoices)** and **Nov 2011: £1,461,756.25 (3,210 invoices)**.
- **UK Concentration (~85% of Gross Sales):** `Online Store - United Kingdom` leads with **£17,454,834.26**, followed by **EIRE (£659,149.00)**, **Netherlands (£554,039.74)**, **Germany (£425,578.38)**, and **France (£350,654.18)**.
- **Regional Return Rates:** **Europe** has the lowest return rate (**7.08%**), compared to **Middle East & Africa (10.02%)**, **Asia-Pacific (10.68%)**, **Unspecified (11.42%)**, and **Americas (12.65%)**.
- **Top Merchandise SKUs (Gross Sales):**
  1. `22423` — *REGENCY CAKESTAND 3 TIER*: **£331,084.27** (26,519 units)
  2. `85123A` — *WHITE HANGING HEART T-LIGHT HOLDER*: **£261,509.93** (94,839 units)
  3. `85099B` — *JUMBO BAG RED RETROSPOT*: **£182,999.67** (97,350 units)
- **Guest vs. Identified Revenue:** Identified customers generate **£16,343,669.02** (85.8% of net revenue); Guest/unknown checkouts generate **£2,713,333.59** (14.2% of net revenue, 22.1% of invoice lines).
- **Top 5 VIP Customers:** `18102` (UK, **£570,380.61**), `14646` (Netherlands, **£523,342.07**), `14156` (EIRE, **£296,249.99**), `14911` (EIRE, **£265,836.95**), `17450` (UK, **£231,550.55**).

---

## 13. Interactive Localhost Dashboard & English Presentation

### Launching the Interactive Localhost Dashboard
Run either launcher in `retail-data-platform/`:
- PowerShell: `.\start_dashboard.ps1`
- Command Prompt: `start_dashboard.bat`
- Direct CLI: `..\.venv\Scripts\python.exe -m streamlit run dashboard\app.py --server.port 8501`

Then open **`http://localhost:8501`** to explore:
1. **Executive Overview** (KPIs, interactive 25-month revenue & invoice trend, guest vs. identified donut, MoM growth table)
2. **Geography & Storefronts** (Top 10 countries with UK toggle, regional return rates, searchable 43-storefront directory)
3. **Products & Customers** (Top SKUs, VIP customers, 4,759-SKU taxonomy explorer, 5,940-customer lifecycle & repeat-buyer cohort analysis)
4. **Pipeline & Data Quality** (Row reconciliation funnel, quarantine breakdown, filterable 30-check DQ scorecard, 1,000-row `fact_sales` preview)
5. **Architecture & LITE Mode** (`architecture.png`, Star Schema dictionary, Target Synapse vs. LITE comparison)

### Regenerating the English PowerPoint Presentation
```powershell
..\.venv\Scripts\python.exe presentation\build_presentation.py
```
Outputs `presentation/Cloud_Retail_Data_Platform_Presentation.pptx` (11 widescreen 16:9 slides with 300-DPI analytics charts).

---

## 14. Known Limitations & Recommended Enhancements

### Current Limitations
1. **Full Refresh Pattern:** Every run overwrites `processed/` and truncates/reloads `dw.*`, which is simple and idempotent at ~1M rows but inefficient at 50M+ rows.
2. **SCD Type 1 Dimensions:** `dim_customer` stores only the most frequent country (losing history for the 13 customers who ordered across multiple countries), and `dim_product` stores only the most frequent description.
3. **Imperative Bash Provisioning:** `infra/*.sh` relies on imperative Azure CLI commands rather than declarative Infrastructure as Code.
4. **Invoice Timestamp Drift:** 83 invoices carry slightly different line-level timestamps; `fact_sales` preserves line-level `invoice_ts`.

### High-Value Recommended Enhancements
1. **Automated Unit Test Suite (`pytest`)**: Add deterministic unit tests for `classify_product()`, overlap deduplication, quarantine precedence, and schema contracts (implemented in `tests/test_pipeline.py`).
2. **Incremental Ingestion & Delta Lake / MERGE**: Track processed `ingest_date` watermarks, process only new partitions, and apply `MERGE` into Delta Lake / Dedicated SQL Pool.
3. **SCD Type 2 Customer & Product History**: Add `effective_from`, `effective_to`, and `is_current` columns to preserve historical country/price/description attributes.
4. **RFM Segmentation & Basket Analysis**: Add a curated `mart_customer_rfm` table scoring Recency, Frequency, and Monetary value for marketing retention campaigns targeting the 22.1% guest segment and repeat buyers.
5. **Infrastructure as Code (Bicep / Terraform) & GitHub Actions CI/CD**: Replace `infra/*.sh` with parameterized Bicep/Terraform templates and automate Python tests, SQL linting, and `tools/build_notebooks.py` checks on pull requests.
6. **Power BI Integration & Azure Monitor Alerts**: Connect Power BI Desktop directly to `semantic.*` views (Synapse Serverless or DuckDB ODBC) and configure Azure Log Analytics alerts on `ops.dq_results` failures.
