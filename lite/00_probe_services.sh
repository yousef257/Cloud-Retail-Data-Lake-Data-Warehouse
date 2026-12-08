#!/usr/bin/env bash
# Finds out which Azure services your (student) subscription can actually create in the allowed regions.
# Creates and immediately deletes a free, empty Azure SQL *logical server* per region.
source "$(dirname "$0")/../infra/config.env"
for R in italynorth spaincentral denmarkeast switzerlandnorth polandcentral; do
  SRV="probe$RANDOM$RANDOM"
  if az sql server create -n "$SRV" -g "$RG" -l "$R" -u probeadmin -p "$SQL_ADMIN_PASSWORD" -o none 2>/tmp/probe_err; then
    echo "Azure SQL server : OK       in $R"; az sql server delete -n "$SRV" -g "$RG" --yes -o none
  else
    echo "Azure SQL server : BLOCKED  in $R ($(grep -o 'Code: [A-Za-z]*' /tmp/probe_err | head -1))"
  fi
done
echo "--- PostgreSQL flexible server (availability only, nothing is created)"
for R in italynorth spaincentral denmarkeast switzerlandnorth polandcentral; do
  if az postgres flexible-server list-skus -l "$R" -o none 2>/tmp/probe_err; then echo "PostgreSQL       : OK       in $R"
  else echo "PostgreSQL       : BLOCKED  in $R"; fi
done
