#!/usr/bin/env bash
set -euo pipefail

# Load your .env
if [ -f .env ]; then
  set -a; source ./.env; set +a
else
  echo "Missing .env. Run scripts/bootstrap-env.sh first." >&2
  exit 1
fi

# Helpful echo
echo "Using RG=$AZURE_RESOURCE_GROUP, STG=$AZURE_STORAGE_ACCOUNT, SEARCH=$AZURE_SEARCH_SERVICE, KV=$AZURE_KEYVAULT_NAME"

# Resource IDs
RG_ID=$(az group show -n "$AZURE_RESOURCE_GROUP" --query id -o tsv)
STG_ID=$(az storage account show -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_STORAGE_ACCOUNT" --query id -o tsv)
SEARCH_ID=$(az resource show -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_SEARCH_SERVICE" --resource-type Microsoft.Search/searchServices --query id -o tsv)
KV_ID=$(az keyvault show -n "$AZURE_KEYVAULT_NAME" --query id -o tsv)

# Your user → upload blobs with --auth-mode login
USER_ID=$(az ad signed-in-user show --query id -o tsv)
echo "Granting Storage Blob Data Contributor to your user ($USER_ID)…"
az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User --role "Storage Blob Data Contributor" --scope "$STG_ID" || true

# Service Principal (from .env) → permissions for CI/ingestion
if [[ -n "${AZURE_PRINCIPAL_OBJECT_ID:-}" ]]; then
  echo "Granting roles to SP ($AZURE_PRINCIPAL_OBJECT_ID)…"
  # Storage read (change to Contributor if it needs to write)
  az role assignment create --assignee "$AZURE_PRINCIPAL_OBJECT_ID" --role "Storage Blob Data Reader" --scope "$STG_ID" || true
  # Search write for ingestion
  az role assignment create --assignee "$AZURE_PRINCIPAL_OBJECT_ID" --role "Search Index Data Contributor" --scope "$SEARCH_ID" || true
  # Key Vault secrets read
  az role assignment create --assignee "$AZURE_PRINCIPAL_OBJECT_ID" --role "Key Vault Secrets User" --scope "$KV_ID" || true
else
  echo "AZURE_PRINCIPAL_OBJECT_ID is empty; skipping SP grants."
fi

echo "RBAC role assignments requested. It can take a couple of minutes to propagate."
