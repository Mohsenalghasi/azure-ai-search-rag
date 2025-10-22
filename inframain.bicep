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

@description('Search SKU (basic for dev)')
@allowed([ 'basic', 'standard' ])
param searchSku string = 'basic'

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${namePrefix}-kv'
  location: resourceGroup().location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: { name: 'standard', family: 'A' }
    enableRbacAuthorization: true
    softDeleteRetentionInDays: 7
    enablePurgeProtection: true
    publicNetworkAccess: 'enabled'
  }
}

resource srch 'Microsoft.Search/searchServices@2023-11-01' = {
  name: '${namePrefix}-srch'
  location: resourceGroup().location
  tags: tags
  sku: { name: searchSku }
  properties: {
    publicNetworkAccess: 'enabled'
    partitionCount: 1
    replicaCount: 1
    semanticSearch: 'free'
  }
}

output keyVaultUri string    = kv.properties.vaultUri
output searchEndpoint string = 'https://${srch.name}.search.windows.net'
