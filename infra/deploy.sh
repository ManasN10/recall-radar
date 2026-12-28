#!/bin/bash
# Create or update everything in Azure, then publish the functions. Safe to run again.
# Needs: az (signed in with `az login`), AZURE_SUBSCRIPTION_ID in .env.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AZURE_SUBSCRIPTION_ID:?Set it in .env}"
location=${AZURE_LOCATION:-eastus2}
az account set --subscription "$AZURE_SUBSCRIPTION_ID"
for provider in Microsoft.Web Microsoft.Sql Microsoft.Storage Microsoft.OperationalInsights Microsoft.Insights Microsoft.ManagedIdentity Microsoft.Consumption; do
  az provider register --namespace "$provider" --wait
done
az group create --name recall-radar --location "$location" --tags project=recall-radar --output none
app=$(az deployment group create --resource-group recall-radar --template-file infra/main.bicep \
  --query properties.outputs.functionApp.value --output tsv)
package=$(mktemp -d); trap 'rm -rf "$package"' EXIT
cp functions/function_app.py functions/host.json functions/requirements.txt "$package/"
cp -r radar sql data_ref "$package/"
(cd "$package" && zip -qr app.zip . -x '*__pycache__*')
az functionapp deployment source config-zip --resource-group recall-radar --name "$app" \
  --src "$package/app.zip" --build-remote true
echo "Deployed $app. The first pull runs at 12:00 UTC."
