param(
    [string]$SubscriptionId = $env:AZURE_SUBSCRIPTION_ID,
    [string]$ResourceGroup = $env:AZURE_RESOURCE_GROUP,
    [string]$AccountName = $env:AZURE_AI_ACCOUNT_NAME,
    [string]$ApiVersion = "2025-10-01-preview"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Resolve-AzdValue {
    param([string]$Key)

    if (-not (Get-Command azd -ErrorAction SilentlyContinue)) {
        return $null
    }

    $raw = azd env get-values 2>$null
    if (-not $raw) {
        return $null
    }

    foreach ($line in $raw) {
        if ($line -match "^\s*$Key\s*=\s*`"?(.+?)`"?\s*$") {
            return $Matches[1]
        }
    }

    return $null
}

if (-not $SubscriptionId) { $SubscriptionId = Resolve-AzdValue -Key "AZURE_SUBSCRIPTION_ID" }
if (-not $ResourceGroup) { $ResourceGroup = Resolve-AzdValue -Key "AZURE_RESOURCE_GROUP" }
if (-not $AccountName) { $AccountName = Resolve-AzdValue -Key "AZURE_AI_ACCOUNT_NAME" }

if (-not $SubscriptionId) {
    $SubscriptionId = az account show --query id -o tsv
}

if (-not $SubscriptionId -or -not $ResourceGroup -or -not $AccountName) {
    throw "Missing required values. Need AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, AZURE_AI_ACCOUNT_NAME."
}

$token = az account get-access-token --resource https://management.azure.com --query accessToken -o tsv
if (-not $token) {
    throw "Could not obtain Azure management token."
}

$deployments = @(
    @{ Name = "router-cost"; Mode = "cost" },
    @{ Name = "router-balanced"; Mode = "balanced" },
    @{ Name = "router-quality"; Mode = "quality" }
)

foreach ($deployment in $deployments) {
    $name = $deployment.Name
    $mode = $deployment.Mode

    $uri = "https://management.azure.com/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.CognitiveServices/accounts/$AccountName/deployments/${name}?api-version=$ApiVersion"

    $body = @{
        sku = @{
            name = "GlobalStandard"
            capacity = 10
        }
        properties = @{
            model = @{
                format = "OpenAI"
                name = "model-router"
                version = "2025-11-18"
            }
            routing = @{
                mode = $mode
            }
        }
    } | ConvertTo-Json -Depth 8

    Write-Host "Deploying $name ($mode)..."

    Invoke-RestMethod `
        -Method Put `
        -Uri $uri `
        -Headers @{
            Authorization = "Bearer $token"
            "Content-Type" = "application/json"
        } `
        -Body $body | Out-Null
}

Write-Host "Model router deployments created or updated."
