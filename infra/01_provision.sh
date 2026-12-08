#!/usr/bin/env bash
# Provisions the data lake + Synapse workspace + Spark pool + dedicated SQL pool.
# Safe to re-run: existing resources are reused. Works with Azure for Students.
set -euo pipefail
source "$(dirname "$0")/config.env"

if ! [[ "$CLIENT_IP" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
  echo "ERROR: set CLIENT_IP in infra/config.env to your PC's public IPv4 (whatismyip.com)"; exit 1; fi

echo "-- registering resource providers (first time only, takes a few minutes)"
for p in Microsoft.Storage Microsoft.Synapse Microsoft.Sql Microsoft.Insights; do az provider register -n "$p" -o none; done
for p in Microsoft.Storage Microsoft.Synapse Microsoft.Sql; do
  until [[ "$(az provider show -n "$p" --query registrationState -o tsv)" == "Registered" ]]; do echo "   waiting for $p"; sleep 15; done
done

# ---- resource group: reuse if it exists (student subscriptions often come with one)
if az group show -n "$RG" >/dev/null 2>&1; then
  echo "-- using existing resource group $RG (new resources go to $LOCATION)"
else
  az group create -n "$RG" -l "$LOCATION" -o none
fi

# ---- ADLS Gen2 (hierarchical namespace = true is what makes it a data lake)
if az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" >/dev/null 2>&1; then
  HNS=$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query isHnsEnabled -o tsv)
  [[ "$HNS" == "true" ]] || { echo "ERROR: $STORAGE_ACCOUNT exists WITHOUT hierarchical namespace. Delete it or use another name."; exit 1; }
  echo "-- storage account exists, reusing"
else
  AVAIL=$(az storage account check-name -n "$STORAGE_ACCOUNT" --query nameAvailable -o tsv)
  [[ "$AVAIL" == "true" ]] || { echo "ERROR: storage name '$STORAGE_ACCOUNT' is taken. Change STORAGE_ACCOUNT in config.env."; exit 1; }
  az storage account create -n "$STORAGE_ACCOUNT" -g "$RG" -l "$LOCATION" \
    --sku Standard_LRS --kind StorageV2 --hns true \
    --min-tls-version TLS1_2 --allow-blob-public-access false --https-only true -o none
fi
az storage account blob-service-properties update -n "$STORAGE_ACCOUNT" -g "$RG" \
  --enable-delete-retention true --delete-retention-days 7 \
  --enable-container-delete-retention true --container-delete-retention-days 7 -o none || true

# the signed-in user needs data access to create containers
ME_ID=$(az ad signed-in-user show --query id -o tsv)
SA_ID=$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query id -o tsv)
az role assignment create --assignee-object-id "$ME_ID" --assignee-principal-type User \
  --role "Storage Blob Data Contributor" --scope "$SA_ID" -o none || true
echo "-- waiting for role propagation"; sleep 60
for fs in raw processed curated synapse; do
  az storage fs create -n "$fs" --account-name "$STORAGE_ACCOUNT" --auth-mode login -o none
done

# ---- Synapse workspace
if ! az synapse workspace show -n "$SYNAPSE_WS" -g "$RG" >/dev/null 2>&1; then
  az synapse workspace create -n "$SYNAPSE_WS" -g "$RG" -l "$LOCATION" \
    --storage-account "$STORAGE_ACCOUNT" --file-system synapse \
    --sql-admin-login-user "$SQL_ADMIN_USER" --sql-admin-login-password "$SQL_ADMIN_PASSWORD" -o none
fi
az synapse workspace firewall-rule create --workspace-name "$SYNAPSE_WS" -g "$RG" \
  --name allow-client-ip --start-ip-address "$CLIENT_IP" --end-ip-address "$CLIENT_IP" -o none
# Cloud Shell / Azure services (needed for deployment from Cloud Shell and for pipelines)
az synapse workspace firewall-rule create --workspace-name "$SYNAPSE_WS" -g "$RG" \
  --name AllowAllWindowsAzureIps --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0 -o none

# ---- Spark pool: smallest size, auto-pause after 15 min
if ! az synapse spark pool show --name "$SPARK_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" >/dev/null 2>&1; then
  az synapse spark pool create --name "$SPARK_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" \
    --spark-version 3.4 --node-count 3 --node-size Small \
    --enable-auto-pause true --delay 15 -o none
fi

# ---- dedicated SQL pool (DW100c) - the main cost item; deploy_all.sh pauses it at the end
if [[ "$CREATE_DEDICATED_POOL" == "yes" ]] && ! az synapse sql pool show --name "$SQL_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" >/dev/null 2>&1; then
  az synapse sql pool create --name "$SQL_POOL" --workspace-name "$SYNAPSE_WS" -g "$RG" \
    --performance-level DW100c -o none
fi

WS_MI=$(az synapse workspace show -n "$SYNAPSE_WS" -g "$RG" --query identity.principalId -o tsv)
az role assignment create --assignee-object-id "$WS_MI" --assignee-principal-type ServicePrincipal \
  --role "Storage Blob Data Contributor" --scope "$SA_ID" -o none || true
echo "Provisioning done."
