#!/usr/bin/env bash
# Access control: Entra ID groups + Azure RBAC + POSIX ACLs per zone.
# If the tenant does not let you create groups (common for university accounts), the group-based
# parts are skipped with a warning; the rest of the platform still works.
set -uo pipefail
source "$(dirname "$0")/config.env"
SA_ID=$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query id -o tsv)

mk_group() {  # reuse if exists, create otherwise; prints id or nothing
  local id; id=$(az ad group show --group "$1" --query id -o tsv 2>/dev/null) && { echo "$id"; return; }
  az ad group create --display-name "$1" --mail-nickname "$1" --query id -o tsv 2>/dev/null
}
ENG=$(mk_group sg-retail-engineers || true); ANA=$(mk_group sg-retail-analysts || true)

if [[ -z "${ENG:-}" || -z "${ANA:-}" ]]; then
  echo "WARNING: cannot create Entra ID groups in this tenant -> skipping group RBAC/ACLs."
  echo "         Ask the tenant admin for two groups (engineers, analysts) and re-run this script."
  touch /tmp/retail_no_groups
else
  rm -f /tmp/retail_no_groups
  echo "engineers=$ENG analysts=$ANA"
  az role assignment create --assignee-object-id "$ENG" --assignee-principal-type Group \
    --role "Storage Blob Data Contributor" --scope "$SA_ID" -o none
  if az synapse workspace show -n "$SYNAPSE_WS" -g "$RG" >/dev/null 2>&1; then
    az synapse role assignment create --workspace-name "$SYNAPSE_WS" --role "Synapse Contributor" --assignee-object-id "$ENG" -o none
    az synapse role assignment create --workspace-name "$SYNAPSE_WS" --role "Synapse User" --assignee-object-id "$ANA" -o none
  else
    echo "NOTE: no Synapse workspace (LITE mode) -> skipping Synapse role assignments; storage RBAC + ACLs still applied."
  fi
  set_acl() { az storage fs access set-recursive -f "$1" -p / --acl "$2" --account-name "$STORAGE_ACCOUNT" --auth-mode login -o none; }
  set_acl raw       "user::rwx,group::---,other::---,group:$ENG:rwx,default:group:$ENG:rwx"
  set_acl processed "user::rwx,group::---,other::---,group:$ENG:rwx,default:group:$ENG:rwx"
  set_acl curated   "user::rwx,group::---,other::---,group:$ENG:rwx,group:$ANA:r-x,default:group:$ENG:rwx,default:group:$ANA:r-x"
fi

if [[ "$LOCKDOWN_NETWORK" == "yes" ]]; then
  az storage account update -n "$STORAGE_ACCOUNT" -g "$RG" --default-action Deny --bypass AzureServices -o none
  az storage account network-rule add --account-name "$STORAGE_ACCOUNT" -g "$RG" --ip-address "$CLIENT_IP" -o none
  echo "Storage firewall: deny by default (your IP $CLIENT_IP allowed)."
else
  echo "Storage firewall left open (LOCKDOWN_NETWORK=no). Set it to yes in config.env once everything works."
fi
echo "Next (Synapse mode only): synapse/sql/dedicated/04_security.sql (skipped automatically when groups are missing)."
echo "Verify: az storage fs access show -f curated -p / --account-name $STORAGE_ACCOUNT --auth-mode login"
