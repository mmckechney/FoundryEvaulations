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

var foundryUserRoleDefinitionId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'
var cognitiveServicesOpenAIUserRoleDefinitionId = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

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
  identity: {
    type: 'SystemAssigned'
  }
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

resource aiProject 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  name: aiProjectName
  parent: aiAccount
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    description: '${aiProjectName} project'
    displayName: aiProjectName
  }
}

// Foundry User on project scope — required for portal Memory section
resource projectManagedIdentityFoundryUserRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: aiProject
  name: guid(aiProject.id, foundryUserRoleDefinitionId)
  properties: {
    principalId: aiProject.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleDefinitionId)
  }
}

// Cognitive Services OpenAI User on account scope — required for ARA token acquisition
// so the agent managed identity can call model deployments from the playground
resource projectManagedIdentityCogServicesOpenAIUserRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: aiAccount
  name: guid(aiAccount.id, aiProject.id, cognitiveServicesOpenAIUserRoleDefinitionId)
  properties: {
    principalId: aiProject.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAIUserRoleDefinitionId)
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup().name
output AZURE_LOCATION string = location
output AZURE_AI_ACCOUNT_NAME string = aiAccount.name
output AZURE_AI_PROJECT_NAME string = aiProject.name
output AZURE_AI_PROJECT_ID string = aiProject.id
output AZURE_AI_PROJECT_ENDPOINT string = aiProject.properties.endpoints['AI Foundry API']
output AZURE_STORAGE_ACCOUNT_NAME string = storage.name
output AZURE_KEY_VAULT_NAME string = keyVault.name
output APPLICATIONINSIGHTS_CONNECTION_STRING string = appInsights.properties.ConnectionString
output JUDGE_MODEL_DEPLOYMENT string = 'router-balanced'
output AZURE_AI_MODEL_ROUTER_BALANCED string = 'router-balanced'
output FOUNDRY_PROJECT_ENDPOINT string = aiProject.properties.endpoints['AI Foundry API']
