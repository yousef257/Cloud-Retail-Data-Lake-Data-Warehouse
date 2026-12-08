# LITE mode: run the project WITHOUT Synapse

Use this when the subscription cannot create a Synapse workspace (e.g. Azure for Students:
`UnsupportedRegion` / `SqlServerRegionDoesNotAllowProvisioning`). The data lake is still real ADLS Gen2.

| Brief requirement | Synapse mode (`synapse/`) | LITE mode (`lite/`) |
|---|---|---|
| Upload CSV/JSON to ADLS Gen2 | same | same (`ingestion/`) |
| raw / processed / curated zones | same | same |
| Query lake files with SQL | Synapse serverless SQL | DuckDB views over the lake files (`lake.*`) |
| Transform data | Synapse Spark / PySpark | Python (pandas) - same verified logic |
| Convert to Parquet | PySpark | pandas/pyarrow |
| Dimensional model | 5 tables | same 5 tables |
| External tables / views | serverless external tables | DuckDB `lake.*` and `semantic.*` views |
| Load a warehouse | dedicated SQL pool | DuckDB warehouse `dw.*` (and optionally Azure SQL Database) |
| Data quality | notebook 03 + SQL procedure | same checks, in `01_` and `02_` scripts |
| Access control | RBAC + ACLs + SQL roles | RBAC/ACLs on the storage account (`infra/02_security.sh`) |

**It deviates from the brief** (no Synapse Spark / serverless / dedicated pool). Tell your instructor and keep
the `synapse/` folder as the target design for a subscription that supports it.

## Run it (Cloud Shell, after the storage account and raw files exist)
```bash
cd ~/retail-data-platform
pip install --user -r lite/requirements_lite.txt          # pymssql may be skipped if it fails (only for Azure SQL)
python3 ingestion/prepare_source.py ~/online_retail_II.xlsx ~/csv     # skip if ~/csv already exists
bash ingestion/upload_to_lake.sh ~/csv                                # raw zone (skip if already uploaded)
python3 lite/01_run_lake_pipeline.py stretail263205                   # raw -> processed -> curated + DQ
python3 lite/02_sql_layer_duckdb.py stretail263205                    # SQL layer + warehouse + DQ + queries
```
Expected: `DONE: processed 1,038,799 rows ...`, then 9 PASS warehouse checks and a revenue table.

## Optional: a cloud warehouse in Azure SQL Database
```bash
bash lite/00_probe_services.sh                       # which region lets you create Azure SQL?
source infra/config.env; REGION=<ok region>; SRV=sqlretail$RANDOM
az sql server create -n $SRV -g $RG -l $REGION -u sqladminuser -p "$SQL_ADMIN_PASSWORD"
az sql server firewall-rule create -g $RG -s $SRV -n azure --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
az sql db create -g $RG -s $SRV -n retaildw --service-objective Basic     # a few dollars per month
python3 lite/03_load_azure_sql.py $SRV.database.windows.net retaildw sqladminuser "$SQL_ADMIN_PASSWORD"
```
Delete the server afterwards: `az sql server delete -g $RG -n $SRV --yes`.

## What was verified
`01_run_lake_pipeline.py` logic ran end to end on all 1,067,371 rows against a local stand-in for the lake
(same numbers as before: 1,038,799 fact rows, 28 checks pass, 2 warnings). NOT run here: the real ADLS calls,
Parquet writing (no pyarrow in the build environment), DuckDB (`02_`) and Azure SQL (`03_`).
