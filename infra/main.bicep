targetScope = 'resourceGroup'

@description('Prefix, e.g., protoguide-westus2')
param namePrefix string = 'protoguide-westus2'

@description('Common tags')
param tags object = {
  project: 'protoguide'
  env: 'dev'
  owner: 'mohsen'
  dataClass: 'internal'
}

@description('Location for resources')
param location string = resourceGroup().location

@description('Search SKU (basic for dev)')
@allowed([ 'basic', 'standard' ])
param searchSku string = 'basic'

//
// Key Vault (RBAC mode)
//
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${namePrefix}-kv'
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: { name: 'standard', family: 'A' }
    enableRbacAuthorization: true
    softDeleteRetentionInDays: 7
    enablePurgeProtection: true
    publicNetworkAccess: 'enabled' // prod: 'disabled' + private endpoints
  }
}

//
// Azure AI Search
//
resource srch 'Microsoft.Search/searchServices@2023-11-01' = {
  name: '${namePrefix}-srch'
  location: location
  tags: tags
  sku: { name: searchSku }
  properties: {
    publicNetworkAccess: 'enabled' // prod: switch to Private Endpoints
    partitionCount: 1
    replicaCount: 1
    semanticSearch: 'free'
  }
}

//
// Storage Account + docs container
//
@description('Globally unique, 3-24 chars, lower case, no dashes. Defaults to prefix+"sa" sanitized.')
param storageName string = toLower(replace('${namePrefix}sa', '-', ''))

resource sa 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: storageName
  location: location
  tags: tags
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    // dev: allow shared key; prod: set to false and use AAD + MI only
    allowSharedKeyAccess: true
  }
}

resource docsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = {
  name: '${sa.name}/default/docs'
  properties: {
    publicAccess: 'None'
  }
}

//
// Useful outputs
//
output keyVaultUri string = kv.properties.vaultUri
output searchEndpoint string = 'https://${srch.name}.search.windows.net'
output blobEndpoint string = sa.properties.primaryEndpoints.blob
