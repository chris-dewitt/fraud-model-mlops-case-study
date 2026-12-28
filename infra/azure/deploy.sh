#!/usr/bin/env bash
# Deploy the fraud API to Azure Container Apps from your own machine.
#
#   IMAGE=ghcr.io/<owner>/<repo>/fraud-api@sha256:<digest> ./infra/azure/deploy.sh
#
# Optional environment variables:
#   RG             resource group (default rg-fraud-api-demo)
#   LOCATION       region (default eastus)
#   ALLOWED_CIDR   only this CIDR may call the API, e.g. "$(curl -s https://api.ipify.org)/32"
#   BUDGET_EMAIL   create a $5/month budget alert to this address (recommended)
#   LOGS           "true" to enable capped Log Analytics
set -euo pipefail
cd "$(dirname "$0")"

: "${IMAGE:?set IMAGE to a ghcr.io image pinned by digest (see docs/azure.md)}"
RG="${RG:-rg-fraud-api-demo}"
LOCATION="${LOCATION:-eastus}"
ALLOWED_CIDR="${ALLOWED_CIDR:-}"
BUDGET_EMAIL="${BUDGET_EMAIL:-}"
LOGS="${LOGS:-false}"

# Refuse mutable tags: a digest guarantees Azure runs exactly the image CI built and tested.
if [[ "$IMAGE" != *@sha256:* ]]; then
  echo "IMAGE must be pinned by digest (…@sha256:…), not a tag." >&2
  exit 1
fi

az account show --query "{subscription:name, id:id}" -o table

# One-time per subscription; no-ops once registered.
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

az group create --name "$RG" --location "$LOCATION" \
  --tags project=fraud-model-mlops-case-study environment=demo -o none

az deployment group create --resource-group "$RG" --name fraud-api \
  --template-file main.bicep \
  --parameters image="$IMAGE" allowedCidr="$ALLOWED_CIDR" enableLogAnalytics="$LOGS" \
  -o none

if [[ -n "$BUDGET_EMAIL" ]]; then
  az deployment group create --resource-group "$RG" --name fraud-api-budget \
    --template-file budget.bicep --parameters contactEmail="$BUDGET_EMAIL" -o none \
    || echo "warning: budget not created (not every subscription offer supports budgets); add one in Cost Management" >&2
fi

URL="$(az deployment group show --resource-group "$RG" --name fraud-api \
  --query properties.outputs.url.value -o tsv)"
echo "Deployed: $URL"
echo "Smoke test: ../../scripts/azure_smoke.sh $URL"
echo "Tear down:  RG=$RG ./teardown.sh"
