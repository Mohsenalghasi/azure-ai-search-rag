#!/usr/bin/env bash
set -euo pipefail
# Note: do not run this with "bash -x" or save its output to a log file.
# The trace prints the service principal secret in plain text.
export MSYS_NO_PATHCONV=1
RG_NAME="protoguide-rg"
PREFIX="protoguide-westus2"

STORAGE_NAME=""   # set to override; else auto-detect or PREFIX+"sa"
SEARCH_NAME=""    # set to override; else auto-detect or PREFIX+"-srch"
KV_NAME=""        # set to override; else auto-detect or PREFIX+"-kv"

CREATE_SP="yes"
SP_NAME="protoguide-sp"
SP_ROLE="Contributor"  # add "User Access Administrator" later if you want it to grant RBAC

az account show >/dev/null 2>&1 || az login --use-device-code >/dev/null

SUB_ID=$(az account show --query id -o tsv)
TENANT_ID=$(az account show --query tenantId -o tsv)
SUB_NAME=$(az account show --query name -o tsv)

az group show -n "$RG_NAME" >/dev/null

# ---- discover names if empty
if [ -z "$STORAGE_NAME" ]; then
  STORAGE_NAME=$(az resource list -g "$RG_NAME" --resource-type "Microsoft.Storage/storageAccounts" --query "[0].name" -o tsv 2>/dev/null || true)
  [ -n "$STORAGE_NAME" ] || STORAGE_NAME=$(echo "${PREFIX}sa" | tr '[:upper:]' '[:lower:]' | tr -d '-')
fi
if [ -z "$SEARCH_NAME" ]; then
  SEARCH_NAME=$(az resource list -g "$RG_NAME" --resource-type "Microsoft.Search/searchServices" --query "[0].name" -o tsv 2>/dev/null || true)
  [ -n "$SEARCH_NAME" ] || SEARCH_NAME="${PREFIX}-srch"
fi
if [ -z "$KV_NAME" ]; then
  KV_NAME=$(az resource list -g "$RG_NAME" --resource-type "Microsoft.KeyVault/vaults" --query "[0].name" -o tsv 2>/dev/null || true)
  [ -n "$KV_NAME" ] || KV_NAME="${PREFIX}-kv"
fi

STG_ID=$(az storage account show -g "$RG_NAME" -n "$STORAGE_NAME" --query id -o tsv 2>/dev/null || true)
SRCH_ID=$(az resource show -g "$RG_NAME" -n "$SEARCH_NAME" --resource-type "Microsoft.Search/searchServices" --query id -o tsv 2>/dev/null || true)
KV_ID=$(az keyvault show -n "$KV_NAME" --query id -o tsv 2>/dev/null || true)

STG_BLOB_ENDPOINT=""
[ -n "$STG_ID" ] && STG_BLOB_ENDPOINT=$(az storage account show -g "$RG_NAME" -n "$STORAGE_NAME" --query "primaryEndpoints.blob" -o tsv)

SEARCH_ENDPOINT="https://${SEARCH_NAME}.search.windows.net"
KV_URI=""
[ -n "$KV_ID" ] && KV_URI=$(az keyvault show -n "$KV_NAME" --query "properties.vaultUri" -o tsv)

AZURE_CLIENT_ID=""
AZURE_CLIENT_SECRET=""
AZURE_PRINCIPAL_OBJECT_ID=""

if [ "$CREATE_SP" = "yes" ]; then
  RG_SCOPE=$(az group show -n "$RG_NAME" --query id -o tsv)
  EXISTING_APP_ID=$(az ad sp list --display-name "$SP_NAME" --query "[0].appId" -o tsv 2>/dev/null || true)
  if [ -z "$EXISTING_APP_ID" ]; then
    SDK_JSON=$(az ad sp create-for-rbac --name "$SP_NAME" --role "$SP_ROLE" --scopes "$RG_SCOPE" --sdk-auth)
    AZURE_CLIENT_ID=$(echo "$SDK_JSON" | sed -n 's/.*"clientId": *"\([^"]*\)".*/\1/p')
    AZURE_CLIENT_SECRET=$(echo "$SDK_JSON" | sed -n 's/.*"clientSecret": *"\([^"]*\)".*/\1/p')
  else
    AZURE_CLIENT_ID="$EXISTING_APP_ID"
    AZURE_CLIENT_SECRET=$(az ad app credential reset --id "$AZURE_CLIENT_ID" --query password -o tsv)
  fi
  AZURE_PRINCIPAL_OBJECT_ID=$(az ad sp show --id "$AZURE_CLIENT_ID" --query id -o tsv)
fi

LOCATION=$(az group show -n "$RG_NAME" --query location -o tsv)

cat > .env <<ENV
AZURE_TENANT_ID=${TENANT_ID}
AZURE_SUBSCRIPTION_ID=${SUB_ID}
AZURE_CLIENT_ID=${AZURE_CLIENT_ID}
AZURE_CLIENT_SECRET=${AZURE_CLIENT_SECRET}
AZURE_PRINCIPAL_OBJECT_ID=${AZURE_PRINCIPAL_OBJECT_ID}

AZURE_RESOURCE_GROUP=${RG_NAME}
AZURE_LOCATION=${LOCATION}

AZURE_STORAGE_ACCOUNT=${STORAGE_NAME}
AZURE_BLOB_ENDPOINT=${STG_BLOB_ENDPOINT}
AZURE_BLOB_CONTAINER=docs

AZURE_SEARCH_SERVICE=${SEARCH_NAME}
AZURE_SEARCH_ENDPOINT=${SEARCH_ENDPOINT}
AZURE_SEARCH_INDEX=docs-index

AZURE_KEYVAULT_NAME=${KV_NAME}
AZURE_KEYVAULT_URI=${KV_URI}

AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_DEPLOYMENT_EMBED=
AZURE_OPENAI_DEPLOYMENT_CHAT=
ENV

cat > env.sample <<ENV
AZURE_TENANT_ID=<tenant-guid>
AZURE_SUBSCRIPTION_ID=<subscription-guid>
AZURE_CLIENT_ID=<service-principal-app-id>
AZURE_CLIENT_SECRET=<service-principal-secret>
AZURE_PRINCIPAL_OBJECT_ID=<service-principal-object-id>

AZURE_RESOURCE_GROUP=${RG_NAME}
AZURE_LOCATION=<region>

AZURE_STORAGE_ACCOUNT=${STORAGE_NAME}
AZURE_BLOB_ENDPOINT=<filled-by-script>
AZURE_BLOB_CONTAINER=docs

AZURE_SEARCH_SERVICE=${SEARCH_NAME}
AZURE_SEARCH_ENDPOINT=https://${SEARCH_NAME}.search.windows.net
AZURE_SEARCH_INDEX=docs-index

AZURE_KEYVAULT_NAME=${KV_NAME}
AZURE_KEYVAULT_URI=<filled-by-script>

AZURE_OPENAI_ENDPOINT=<your-aoai-endpoint>
AZURE_OPENAI_DEPLOYMENT_EMBED=<embedding-deployment-name>
AZURE_OPENAI_DEPLOYMENT_CHAT=<chat-deployment-name>
ENV

echo "Wrote .env and env.sample. Load with: set -a; source ./.env; set +a"
