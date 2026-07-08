param(
    [string]$ServiceName = "hosted-balanced"
)

$ErrorActionPreference = "Stop"

function Get-EnvValue {
    param([string]$Name)
    $line = azd env get-values | Select-String -Pattern "^${Name}="
    if (-not $line) {
        return $null
    }
    $raw = ($line.ToString().Split("=", 2)[1]).Trim()
    return $raw.Trim('"')
}

function Ensure-RoleAssignment {
    param(
        [string]$PrincipalId,
        [string]$Scope,
        [string]$RoleName
    )

    $assignments = az role assignment list `
        --assignee-object-id $PrincipalId `
        --scope $Scope `
        --role $RoleName `
        --output json | ConvertFrom-Json

    if (-not $assignments -or $assignments.Count -eq 0) {
        Write-Host "Creating role assignment: $RoleName on $Scope"
        az role assignment create `
            --assignee-object-id $PrincipalId `
            --assignee-principal-type ServicePrincipal `
            --role $RoleName `
            --scope $Scope `
            --output none
    }
    else {
        Write-Host "Role already assigned: $RoleName on $Scope"
    }
}

$subscriptionId = Get-EnvValue -Name "AZURE_SUBSCRIPTION_ID"
$resourceGroup = Get-EnvValue -Name "AZURE_RESOURCE_GROUP"
$accountName = Get-EnvValue -Name "AZURE_AI_ACCOUNT_NAME"
$projectName = Get-EnvValue -Name "AZURE_AI_PROJECT_NAME"

if (-not $subscriptionId -or -not $resourceGroup -or -not $accountName -or -not $projectName) {
    throw "Missing required azd env values. Ensure AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, AZURE_AI_ACCOUNT_NAME, and AZURE_AI_PROJECT_NAME are set."
}

$agentJson = azd ai agent show $ServiceName --output json | ConvertFrom-Json
$principalId = $agentJson.instance_identity.principal_id

if (-not $principalId) {
    throw "Unable to resolve hosted agent instance identity principal_id for service '$ServiceName'."
}

$accountScope = "/subscriptions/$subscriptionId/resourceGroups/$resourceGroup/providers/Microsoft.CognitiveServices/accounts/$accountName"
$projectScope = "$accountScope/projects/$projectName"

Ensure-RoleAssignment -PrincipalId $principalId -Scope $projectScope -RoleName "Foundry User"
Ensure-RoleAssignment -PrincipalId $principalId -Scope $accountScope -RoleName "Cognitive Services OpenAI User"

Write-Host "Hosted agent RBAC verified for principal: $principalId"
