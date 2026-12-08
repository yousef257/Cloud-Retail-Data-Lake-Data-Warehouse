# Architecture - Cloud Retail Data Lake & Data Warehouse

![architecture](architecture.png)

## 1. Goal
Land raw retail transactions in an Azure data lake, refine them through zones, expose them for ad-hoc
lake queries (Synapse serverless SQL) and load a star schema into a Synapse dedicated SQL pool for BI.

**Dataset:** UCI *Online Retail II* - 1,067,371 invoice lines, 2009-12-01 .. 2011-12-09, 43 countries,
two Excel sheets (`Year 2009-2010`, `Year 2010-2011`).

## 2. Components and why
| Layer | Service | Reason |
|---|---|---|
| Storage | ADLS Gen2 (HNS on, LRS) | Cheap, POSIX ACLs per folder, native to Synapse/Spark |
| Processing | Synapse Spark pool (3 x Small, auto-pause 15 min) | PySpark transforms + Parquet |
| Lake SQL | Synapse serverless SQL | Pay per TB scanned; query CSV/JSON/Parquet in place |
| Warehouse | Synapse dedicated SQL pool (DW100c) | MPP warehouse for BI workloads |
| Orchestration | Synapse pipeline `pl_retail_lake_to_dw` | notebooks -> load -> DQ with failure on bad data |
| Identity | Entra ID groups + managed identity | No keys/passwords in code |

## 3. Lake zones
| Zone (container) | Contents | Format | Writers | Readers |
|---|---|---|---|---|
| `raw` | `online_retail/ingest_date=YYYY-MM-DD/*.csv`, `reference/country_region.json` | CSV, JSON (as received, immutable) | engineers / pipeline | engineers |
| `processed` | `online_retail_clean/invoice_year=/invoice_month=`, `_rejected/`, `_metrics/`, `reference/` | Parquet (snappy), partitioned | Spark | engineers |
| `curated` | `fact_sales/`, `dim_*`, `_dq/dq_results`, `_agg/` | Parquet | Spark | engineers + analysts (r-x) |

## 4. Processing rules (raw -> processed)
1. Read all columns as string with explicit schema, then cast (malformed rows are quarantined, never crash the job).
2. Trim, upper-case stock code and description, collapse whitespace, strip `.0` from customer ids.
3. **Overlap removal:** the two yearly sheets both contain 2010-12-01..09 -> 1,088 invoices / 22,523 rows are kept only from the first file.
4. **Quarantine** (`processed/_rejected`, first matching rule wins): INVOICE_ADJUSTMENT (`A` invoices), NON_POSITIVE_PRICE, NON_POSITIVE_QTY_ON_SALE, CANCEL_WITH_POSITIVE_QTY, MALFORMED_ROW. On this data: 6,049 rows.
5. Cancellations (`C` invoices) are **kept** as negative lines (`is_cancellation = true`) so returns can be analysed.
6. Missing customer id (22.1% of rows) -> customer_key `-1` (Unknown member), not dropped.

## 5. Dimensional model
```mermaid
erDiagram
    FACT_SALES }o--|| DIM_DATE : date_key
    FACT_SALES }o--|| DIM_PRODUCT : product_key
    FACT_SALES }o--|| DIM_CUSTOMER : customer_key
    FACT_SALES }o--|| DIM_STORE : store_key
    FACT_SALES { bigint sales_key PK
        varchar invoice_no
        int invoice_line_no
        int date_key FK
        datetime2 invoice_ts
        int product_key FK
        int customer_key FK
        int store_key FK
        int quantity
        decimal unit_price
        decimal line_amount
        bit is_cancellation }
    DIM_DATE { int date_key PK
        date full_date
        int year
        int quarter
        int month
        varchar year_month
        varchar day_name
        bit is_weekend }
    DIM_PRODUCT { int product_key PK
        varchar stock_code
        varchar description
        varchar product_type
        bit is_merchandise }
    DIM_CUSTOMER { int customer_key PK
        varchar customer_id
        date first_order_date
        date last_order_date
        varchar country }
    DIM_STORE { int store_key PK
        varchar store_code
        varchar store_name
        varchar country
        varchar region
        varchar channel }
```
Grain: **one invoice line**. Full column list: [data_dictionary.md](data_dictionary.md).

**Dim Store assumption.** The dataset has no store field. It is an online retailer, so a *store* is modelled as the
online storefront serving an invoice's country (43 stores, `WEB-GB`, `WEB-FR`, ...), enriched with region from the
reference JSON. With real store data only the dimension build in notebook 02 changes.

## 6. Serving layers
* **Serverless SQL** (`synapse/sql/serverless`): data sources per zone, `OPENROWSET` over CSV / JSON / Parquet (with `filepath()` partition pruning), external tables `lake.*`, CETAS aggregate, and `semantic.*` views.
* **Dedicated pool** (`synapse/sql/dedicated`): `stg` (heap, round-robin) -> `dw` (dimensions REPLICATE, fact ROUND_ROBIN + clustered index on `date_key`). `ops.usp_load_dw` does `COPY INTO` with managed identity then full refresh. At ~1M rows a columnstore on 60 distributions compresses poorly, so a clustered B-tree is used; move to `HASH(product_key)` + CCI beyond ~60M rows.

## 7. Data quality
Three enforcement points; ERROR-severity failures stop the pipeline.
1. **Spark** (`03_data_quality`): reconciliation, not-null, validity, uniqueness, referential integrity, revenue reconciliation -> `curated/_dq/dq_results`.
2. **Warehouse** (`ops.usp_run_dq_checks`): staging vs dw counts, key uniqueness, orphan checks, value rules -> `ops.dq_results`, `THROW` on failure.
3. **Quarantine**: bad rows are preserved with a reason instead of being silently dropped.
Results of the validation run on the real data: [data_quality_report.md](data_quality_report.md) (28 pass, 2 warnings, 0 fail).

## 8. Security and access control
| Control | Implementation |
|---|---|
| Identity | Entra groups `sg-retail-engineers`, `sg-retail-analysts`; workspace managed identity for Spark/COPY/serverless (no keys) |
| Storage RBAC | Engineers: *Storage Blob Data Contributor*; analysts: **no** account-wide role |
| Folder ACLs | raw/processed: engineers only; curated: analysts `r-x` (default ACLs inherit) |
| Synapse RBAC | Engineers *Synapse Contributor*; analysts *Synapse User* |
| Warehouse | `role_analyst`: SELECT on `dw` only, DENY on `stg`/`ops`; `role_engineer` operates the load; dynamic masking on `dim_customer.customer_id` |
| Network / platform | public blob access off, TLS 1.2, firewall default-deny + trusted Azure services, soft delete 7 days; diagnostic logs to Log Analytics (template in script) |

## 9. Cost controls
Spark pool auto-pauses (15 min); pause the dedicated pool when idle (`az synapse sql pool pause`); serverless is pay-per-scan and Parquet + partition pruning minimises it; LRS storage.

## 10. Known limitations / next steps
* Full refresh each run (idempotent, fine at this size). Incremental: process only new `ingest_date` partitions and `MERGE` into the warehouse.
* Dim Customer / Product are SCD type 1.
* 83 invoices carry more than one timestamp; the fact keeps line-level time.
* 13 customers appear in more than one country; the dimension uses the most frequent.
* Infrastructure as code is Azure CLI; convert to Bicep/Terraform for CI/CD.

---

## 11. Deployment actually executed: LITE mode (Azure for Students)

Sections 1-10 describe the **target design** (`synapse/`). It could not be deployed on the subscription used for this
project, so the platform was deployed in **LITE mode** (`lite/`): same ADLS Gen2 lake, same cleaning rules, same star
schema and same data-quality checks, with the Synapse compute/SQL services replaced by Python + DuckDB.

### 11.1 Why Synapse was not deployed
The subscription (Azure for Students) is restricted by policy to 5 regions. Creating the Synapse workspace was attempted in all of them:

| Region | Result |
|---|---|
| switzerlandnorth | SQL servers cannot be created for this subscription at this time (`SqlServerRegionDoesNotAllowProvisioning`) |
| polandcentral | same as above |
| italynorth | Synapse not enabled for the subscription in this region (support ticket required) |
| spaincentral | same as above |
| denmarkeast | Synapse not available in this region |

The storage account, containers and RBAC were created successfully before the failure.

### 11.2 Requirement-by-requirement mapping

| Requirement | Target design (`synapse/`) | LITE deployment (executed) |
|---|---|---|
| Upload CSV/JSON/Parquet to ADLS Gen2 | `ingestion/` | **Same - executed.** CSV (2 files) + JSON reference in `raw`, partitioned by `ingest_date` |
| raw / processed / curated zones | containers | **Same - executed** |
| Query lake files | Synapse serverless SQL (`OPENROWSET`) | DuckDB views `lake.*` over the downloaded lake files (`lite/02_sql_layer_duckdb.py`) |
| Transform | Synapse Spark / PySpark notebooks | pandas, same functions as `local_validation/run_pipeline.py` (`lite/01_run_lake_pipeline.py`) |
| Convert to Parquet | PySpark | pandas + pyarrow, snappy; `processed` partitioned by year/month |
| Dimensional model | 5 tables | **Same 5 tables - executed** (fact_sales 1,038,799 rows; dim_date 1,095; dim_product 4,759; dim_customer 5,940; dim_store 43) |
| External tables / views | serverless external tables + views | DuckDB `lake.*` views (external-table equivalent) and `semantic.*` views |
| Load curated into a warehouse | dedicated SQL pool | DuckDB warehouse `dw.*`, persisted to `curated/_warehouse/retail_dw.duckdb`; optional Azure SQL via `lite/03_load_azure_sql.py` |
| Data-quality checks | notebook 03 + `ops.usp_run_dq_checks` | **Executed:** 28 lake checks pass (2 warnings, 0 fail) + 9 warehouse checks pass |
| Access control | Entra groups, RBAC, ACLs, SQL roles | Storage RBAC + per-zone ACLs (`infra/02_security.sh`), auth via Entra ID (`--auth-mode login`), public blob access off, TLS 1.2. SQL roles/masking exist only in the Synapse design |

### 11.3 Status of the target-design artifacts
`synapse/` notebooks, serverless/dedicated SQL and the pipeline JSON are complete, syntactically valid and mirror the
logic that was executed in LITE mode, but they have **not been run on Azure** (no Synapse workspace was obtainable).
They are kept as the deployable design for a subscription that supports Synapse; only `LOCATION` in `infra/config.env` changes.

### 11.4 Security notes
* Network lockdown (`LOCKDOWN_NETWORK`) is `no` by default to avoid locking out Cloud Shell; set to `yes` for production.
* Diagnostic logging to Log Analytics is a recommendation, not implemented in the scripts.
* No credentials are stored in the repository: `SQL_ADMIN_PASSWORD` in `config.env` is a placeholder.

### 11.5 Execution evidence (Azure Cloud Shell, 2026-12-01)
Storage account `stretail263205`, resource group `R5DMT`. Commands run in order:
`ingestion/prepare_source.py` -> `ingestion/upload_to_lake.sh` -> `lite/01_run_lake_pipeline.py` -> `lite/02_sql_layer_duckdb.py`.

**Raw zone** (`az storage fs file list -f raw`): `online_retail/ingest_date=2026-12-01/Year_2009-2010.csv` (46,489,852 B),
`.../Year_2010-2011.csv` (47,759,026 B), `reference/country_region.json` (4,434 B).

**Lake pipeline** (`01_run_lake_pipeline.py`): `DONE: processed 1,038,799 rows; fact_sales 1,038,799 rows; 28 checks passed`
(2 warnings: customers in >1 country; invoices with >1 timestamp).

**Warehouse load** (`02_sql_layer_duckdb.py`): dw.dim_date 1,095 | dw.dim_product 4,759 | dw.dim_customer 5,940 |
dw.dim_store 43 | dw.fact_sales 1,038,799 rows.

**Warehouse data-quality checks - 9/9 PASS (0 violations each):** row count dw = lake; orphans on product_key, customer_key,
store_key, date_key; unit_price > 0; sales qty > 0 / cancellations qty < 0; line_amount = quantity * unit_price; revenue dw = processed.

**Sample analytics from `semantic.vw_monthly_revenue`** (first 6 months):

| year_month | net_revenue (GBP) | invoices |
|---|---:|---:|
| 2009-12 | 799,847.11 | 2,083 |
| 2010-01 | 624,032.89 | 1,405 |
| 2010-02 | 532,717.85 | 1,440 |
| 2010-03 | 765,848.76 | 2,088 |
| 2010-04 | 644,174.79 | 1,766 |
| 2010-05 | 615,322.83 | 1,907 |

**Top 5 stores by gross sales:** Online Store - United Kingdom 17,454,834.26; EIRE 659,149.00; Netherlands 554,039.74;
Germany 425,578.38; France 350,654.18.

**Persisted warehouse:** `curated/_warehouse/retail_dw.duckdb`.

### 11.6 Access-control evidence (executed in Cloud Shell)
Entra ID groups `sg-retail-engineers` (id `59de4248-...`) and `sg-retail-analysts` (id `7ea75872-...`) were created.
The first `02_security.sh` run hit a transient `PrincipalNotFound` (Entra replication delay right after group creation);
the RBAC assignment and ACLs were re-applied manually and verified:

| Control | Result |
|---|---|
| Azure RBAC on `stretail263205` | `Storage Blob Data Contributor` for the deploying user and for `sg-retail-engineers`; **no account-wide role for analysts** |
| ACL `curated` (`az storage fs access show -f curated -p /`) | `user::rwx, group::---, group:<engineers>:rwx, group:<analysts>:r-x, mask::rwx, other::---` + identical `default:` entries (new files inherit) |
| ACL `raw`, `processed` | engineers `rwx` only (applied with the same script; others have no access) |
| Network | public blob access off, TLS 1.2, HTTPS only; storage firewall left open (`LOCKDOWN_NETWORK=no`) so Cloud Shell keeps access |
| Not applicable in LITE mode | Synapse roles, warehouse SQL roles and dynamic data masking (they exist only in `synapse/sql/dedicated/04_security.sql`) |

Limitation: no user was added to either group, so analyst read-only access was configured but not exercised in a live test.
