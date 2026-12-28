#!/usr/bin/env bash
# One-time setup so GitHub Actions can deploy WITHOUT any stored Azure secret.
#
# Creates an Entra ID app whose only credential is a federated trust: Azure
# accepts short-lived OIDC tokens that GitHub issues to jobs running in this
# repository's "azure" environment, and nothing else. The app gets Contributor
# on ONE resource group, not the subscription.
#
#   REPO=<owner>/<repo> ./infra/azure/setup_github_oidc.sh
set -euo pipefail

: "${REPO:?set REPO=<owner>/<repo>}"
RG="${RG:-rg-fraud-api-demo}"
LOCATION="${LOCATION:-eastus}"
APP_NAME="${APP_NAME:-gh-fraud-api-deployer}"

SUB_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"

# Subscription-level steps the workflow is deliberately not allowed to do.
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az group create --name "$RG" --location "$LOCATION" \
  --tags project=fraud-model-mlops-case-study environment=demo -o none

APP_ID="$(az ad app list --display-name "$APP_NAME" --query '[0].appId' -o tsv)"
if [[ -z "$APP_ID" ]]; then
  APP_ID="$(az ad app create --display-name "$APP_NAME" --query appId -o tsv)"
fi
az ad sp show --id "$APP_ID" >/dev/null 2>&1 || az ad sp create --id "$APP_ID" -o none

# Trust only jobs that run in the repo's "azure" environment (which can require approval).
CRED_NAME="github-${REPO//\//-}-azure-env"
if ! az ad app federated-credential list --id "$APP_ID" --query "[?name=='$CRED_NAME']" -o tsv | grep -q .; then
  az ad app federated-credential create --id "$APP_ID" --parameters "{
    \"name\": \"$CRED_NAME\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"repo:${REPO}:environment:azure\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" -o none
fi

az role assignment create --assignee "$APP_ID" --role Contributor \
  --scope "/subscriptions/$SUB_ID/resourceGroups/$RG" -o none

cat <<OUT

Done. In GitHub: Settings -> Environments -> New environment "azure"
(optionally add yourself as a required reviewer), then add these
environment VARIABLES (they are identifiers, not secrets):

  AZURE_CLIENT_ID        $APP_ID
  AZURE_TENANT_ID        $TENANT_ID
  AZURE_SUBSCRIPTION_ID  $SUB_ID
  AZURE_RESOURCE_GROUP   $RG

To remove the GitHub trust later:  az ad app delete --id $APP_ID
OUT
