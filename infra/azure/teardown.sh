#!/usr/bin/env bash
# Delete everything the demo created. Run this when you're done showing it.
set -euo pipefail
RG="${RG:-rg-fraud-api-demo}"

if [[ "$(az group exists --name "$RG")" != "true" ]]; then
  echo "Resource group $RG does not exist; nothing to delete."
  exit 0
fi
echo "Deleting resource group $RG and everything in it..."
az group delete --name "$RG" --yes
echo "az group exists --name $RG -> $(az group exists --name "$RG")"
