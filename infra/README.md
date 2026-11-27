# Infra

`main.bicep` creates Key Vault (RBAC mode), Azure AI Search and a Storage account with a private `docs` container.

```bash
az deployment group create -g <resource-group> -f infra/main.bicep -p namePrefix=<prefix>
```

Public network access is on to keep the dev setup simple. For anything real, switch to private endpoints.
