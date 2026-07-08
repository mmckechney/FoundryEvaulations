targetScope = 'resourceGroup'

@description('Primary deployment location.')
param location string = resourceGroup().location

@description('Azure AI Foundry account name.')
param aiAccountName string = 'aifoundry${uniqueString(subscription().id, resourceGroup().id)}'

@description('Azure AI Foundry project name.')
param aiProjectName string = 'proj-multiagent-demo'

@description('Storage account name.')
param storageName string = 'st${substring(uniqueString(subscription().id, resourceGroup().id), 0, 13)}'

@description('Key Vault name.')
param keyVaultName string = 'kv-${substring(uniqueString(subscription().id, resourceGroup().id), 0, 13)}'

@description('Application Insights name.')
param appInsightsName string = 'appi-${substring(uniqueString(subscription().id, resourceGroup().id), 0, 13)}'

@description('Judge model name.')
param judgeModelName string = 'gpt-4.1-mini'

@description('Judge model version.')
param judgeModelVersion string = '2025-04-14'

@description('SKU for the judge deployment.')
param judgeDeploymentSkuName string = 'GlobalStandard'

@description('Capacity for the judge deployment.')
param judgeDeploymentCapacity int = 10

@description('Judge model deployment name used for synthetic data and evaluation.')
param judgeDeploymentName string = 'gpt41mini-judge'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    publicNetworkAccess: 'Enabled'
    enabledForDeployment: false
    enabledForTemplateDeployment: false
    enabledForDiskEncryption: false
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
  }
}

resource aiAccount 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: aiAccountName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: aiAccountName
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: false
    allowProjectManagement: true
  }
}

resource judgeDeployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  name: judgeDeploymentName
  parent: aiAccount
  sku: {
    name: judgeDeploymentSkuName
    capacity: judgeDeploymentCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: judgeModelName
      version: judgeModelVersion
    }
  }
}

resource aiProject 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  name: aiProjectName
  parent: aiAccount
  location: location
  properties: {}
}

output AZURE_RESOURCE_GROUP string = resourceGroup().name
output AZURE_AI_ACCOUNT_NAME string = aiAccount.name
output AZURE_AI_PROJECT_NAME string = aiProject.name
output AZURE_AI_PROJECT_ENDPOINT string = aiProject.properties.endpoints['AI Foundry API']
output AZURE_STORAGE_ACCOUNT_NAME string = storage.name
output AZURE_KEY_VAULT_NAME string = keyVault.name
output APPLICATIONINSIGHTS_CONNECTION_STRING string = appInsights.properties.ConnectionString
output JUDGE_MODEL_DEPLOYMENT string = judgeDeployment.name
