# Cloud Retail Data Lake & Data Warehouse (Azure)

ADLS Gen2 (raw / processed / curated) -> Synapse Spark (PySpark -> Parquet) -> Synapse serverless SQL
(external tables + views) -> Synapse dedicated SQL pool (star schema), with data-quality checks, RBAC/ACLs and docs.

## What was verified and what was not
| Item | Status |
|---|---|
| Source archive extracted, profiled, cleaned on the full 1,067,371 rows | Done here |
| Cleaning rules, star schema, 30 DQ checks, sample analytics | **Executed** (`local_validation/run_pipeline.py`, pandas + SQLite stand-in) - all pass |
| PySpark notebooks, T-SQL scripts, az CLI scripts, pipeline JSON | Written to mirror the verified logic; **syntax-checked only** (no Azure subscription / Spark in the build environment) |

Expect small first-run fixes when deploying (names, passwords, region/SKU quotas).

> **Status:** this project was executed in LITE mode because Synapse could not be created on the Azure for Students subscription (see `docs/architecture.md` section 11).
>
> **No Synapse on your subscription?** Use `lite/` (see `lite/README_LITE.md`): same lake, same star schema, runs with Python + DuckDB.

## Layout
```
dashboard/       app.py, data_loader.py (interactive Streamlit + Plotly localhost dashboard)
presentation/    build_presentation.py, Cloud_Retail_Data_Platform_Presentation.pptx (English deck)
docs/            COMPLETE_PROJECT_GUIDE.md, architecture.md (+png), data_dictionary.md, data_quality_report.md
infra/           config.env, 01_provision.sh, 02_security.sh, deploy_all.sh
ingestion/       prepare_source.py (xlsx->csv), upload_to_lake.py / .sh
lite/            00_probe_services.sh, 01_run_lake_pipeline.py, 02_sql_layer_duckdb.py, 03_load_azure_sql.py
synapse/
  notebooks/     01_raw_to_processed, 02_processed_to_curated, 03_data_quality (.py + importable .ipynb)
  sql/serverless 01_setup, 02_query_raw_files, 03_external_tables, 04_views
  sql/dedicated  01_create_schema_tables, 02_load_copy_into, 03_dq_checks, 04_security
  pipelines/     pl_retail_lake_to_dw.json
reference/       country_region.json  (JSON source used for Dim Store)
local_validation run_pipeline.py, sample_queries.sql, sample_output/
tests/           test_pipeline.py (unit tests for cleaning, overlap dedup & quarantine rules)
tools/           build_notebooks.py, draw_architecture.py, make_synapse_artifacts.py
```

## Quick Start: Localhost Dashboard, Presentation & Complete Guide
- **Interactive Localhost Dashboard:** run `start_dashboard.bat` or `.\start_dashboard.ps1` (opens on `http://localhost:8501`)
- **PowerPoint Presentation (English):** `presentation/Cloud_Retail_Data_Platform_Presentation.pptx` (regenerate via `python presentation/build_presentation.py`)
- **Complete Project Explanation:** `docs/COMPLETE_PROJECT_GUIDE.md`
- **Unit Tests:** `python -m unittest discover -s tests -v`

## Deploy (order)
**Fast path:** edit `infra/config.env`, `az login`, then `infra/deploy_all.sh online_retail_II.xlsx` (runs all steps below).

1. `source infra/config.env` (edit names/password) -> `infra/01_provision.sh`
2. `python ingestion/prepare_source.py online_retail_II.xlsx ./csv` (after un-7zipping) -> `python ingestion/upload_to_lake.py <account> ./csv reference/country_region.json`
3. In Synapse Studio: import the 3 notebooks and the pipeline; publish.
4. Serverless SQL: create DB `retail_lake`, run `sql/serverless/01..04` (replace `<storage_account>`).
5. Dedicated pool: run `sql/dedicated/01..03` (replace `<storage_account>`).
6. `infra/02_security.sh`, then `sql/dedicated/04_security.sql`.
7. Trigger `pl_retail_lake_to_dw`.

## Headline results from the validation run
Net revenue 19.06M GBP over 25 months; Nov peaks both years; UK = ~85% of gross sales; 22% of lines are guest checkouts; return rate 7-13% by region (see `local_validation/sample_output`).
