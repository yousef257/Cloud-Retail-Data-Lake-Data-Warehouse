#!/usr/bin/env bash
# One-command deployment. Prereqs: az CLI logged in (az login), sqlcmd (go-sqlcmd or mssql-tools18),
# python3 with: pip install openpyxl azure-storage-file-datalake azure-identity
# Usage: infra/deploy_all.sh /path/to/online_retail_II.xlsx
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/config.env
XLSX="${1:?usage: deploy_all.sh path/to/online_retail_II.xlsx}"
WORK=$(mktemp -d)

echo "== 1/8 provision";           bash infra/01_provision.sh
echo "== 2/8 make yourself Entra admin of the workspace (needed for sqlcmd -G and warehouse roles)"
ME_ID=$(az ad signed-in-user show --query id -o tsv); ME_UPN=$(az ad signed-in-user show --query userPrincipalName -o tsv)
az synapse sql ad-admin create --workspace-name "$SYNAPSE_WS" -g "$RG" --display-name "$ME_UPN" --object-id "$ME_ID" -o none
az role assignment create --assignee "$ME_ID" --role "Storage Blob Data Contributor" \
   --scope "$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query id -o tsv)" -o none || true

echo "== 3/8 prepare + upload data"
python3 ingestion/prepare_source.py "$XLSX" "$WORK/csv"
python3 ingestion/upload_to_lake.py "$STORAGE_ACCOUNT" "$WORK/csv" reference/country_region.json

echo "== 4/8 import notebooks + pipeline"
python3 tools/build_notebooks.py >/dev/null
python3 tools/make_synapse_artifacts.py "$WORK/art" "$SPARK_POOL"
for nb in 01_raw_to_processed 02_processed_to_curated 03_data_quality; do
  az synapse notebook create --workspace-name "$SYNAPSE_WS" --name "$nb" --file "@$WORK/art/$nb.json" \
     --spark-pool-name "$SPARK_POOL" -o none
done
az synapse pipeline create --workspace-name "$SYNAPSE_WS" --name pl_retail_lake_to_dw --file "@$WORK/art/pipeline.json" -o none

echo "== 5/8 serverless SQL objects"
MASTER_KEY_PWD="Mk-$(openssl rand -hex 12)!"
SL="$SYNAPSE_WS-ondemand.sql.azuresynapse.net"; DW="$SYNAPSE_WS.sql.azuresynapse.net"
prep() { sed -e "s/<storage_account>/$STORAGE_ACCOUNT/g" -e "s/<generate-a-strong-password>/$MASTER_KEY_PWD/" "$1" > "$WORK/$(basename "$1")"; echo "$WORK/$(basename "$1")"; }
sqlcmd -S "$SL" -d master -G -Q "IF DB_ID('retail_lake') IS NULL CREATE DATABASE retail_lake COLLATE Latin1_General_100_BIN2_UTF8"
sqlcmd -S "$SL" -d retail_lake -G -b -i "$(prep synapse/sql/serverless/01_setup.sql)"

echo "== 6/8 dedicated pool objects"
az synapse sql pool show -n "$SQL_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" --query status -o tsv
for f in 01_create_schema_tables 02_load_copy_into 03_dq_checks; do
  sqlcmd -S "$DW" -d "$SQL_POOL" -G -b -i "$(prep synapse/sql/dedicated/$f.sql)"
done

echo "== 7/8 run the pipeline (Spark notebooks -> load -> DQ)"
RUN=$(az synapse pipeline create-run --workspace-name "$SYNAPSE_WS" --name pl_retail_lake_to_dw \
      --parameters "{\"storage_account\":\"$STORAGE_ACCOUNT\"}" --query runId -o tsv)
while true; do
  ST=$(az synapse pipeline-run show --workspace-name "$SYNAPSE_WS" --run-id "$RUN" --query status -o tsv)
  echo "   pipeline: $ST"; [[ "$ST" =~ ^(Succeeded|Failed|Cancelled)$ ]] && break; sleep 30
done
[[ "$ST" == "Succeeded" ]] || { echo "Pipeline $ST - see Synapse Studio > Monitor (run $RUN)"; exit 1; }

echo "== 8/8 serverless external tables/views, then security"
sqlcmd -S "$SL" -d retail_lake -G -b -i "$(prep synapse/sql/serverless/03_external_tables.sql)"
sqlcmd -S "$SL" -d retail_lake -G -b -i "$(prep synapse/sql/serverless/04_views.sql)"
bash infra/02_security.sh || true
if [[ -f /tmp/retail_no_groups ]]; then echo "skip 04_security.sql (no Entra groups)"; else sqlcmd -S "$DW" -d "$SQL_POOL" -G -b -i synapse/sql/dedicated/04_security.sql || echo "WARNING: warehouse role setup failed - run 04_security.sql manually"; fi
if [[ "$AUTO_PAUSE_POOL" == "yes" ]]; then az synapse sql pool pause -n "$SQL_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" -o none && echo "Dedicated pool PAUSED (resume it before querying the warehouse)."; fi
echo "Done. Pause the dedicated pool when finished:"
echo "  az synapse sql pool pause -n $SQL_POOL --workspace-name $SYNAPSE_WS -g $RG"
