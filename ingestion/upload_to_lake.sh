#!/usr/bin/env bash
# Alternative to upload_to_lake.py using the Azure CLI only.
set -euo pipefail
source "$(dirname "$0")/../infra/config.env"
INGEST=$(date +%F)
for f in "$1"/*.csv; do
  az storage fs file upload -f raw -s "$f" -p "online_retail/ingest_date=$INGEST/$(basename "$f")" \
     --account-name "$STORAGE_ACCOUNT" --auth-mode login --overwrite -o none
done
az storage fs file upload -f raw -s "$(dirname "$0")/../reference/country_region.json" \
   -p reference/country_region.json --account-name "$STORAGE_ACCOUNT" --auth-mode login --overwrite -o none
