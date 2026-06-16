<#
.SYNOPSIS
    Exports failed sign-in events from Microsoft Entra ID for the last N days.

.DESCRIPTION
    Queries the Entra ID sign-in logs via Microsoft Graph and exports
    failed authentications to CSV. Includes user, IP, country, error code,
    and client app. Useful for anomaly detection and compliance reporting.

.PARAMETER Days
    Number of days to look back. Default: 7.

.PARAMETER OutputPath
    Path for the output CSV. Default: .\failed_signins.csv

.PARAMETER TopN
    Number of top offenders to show in the console summary. Default: 10.

.EXAMPLE
    .\Get-FailedSignIns.ps1
    .\Get-FailedSignIns.ps1 -Days 30 -OutputPath C:\Reports\signins.csv

.NOTES
    Requires: Microsoft.Graph PowerShell module
    Scope:    AuditLog.Read.All
    Licence:  Entra ID P1 or P2 required for sign-in log API access.

    List signIns — Graph API:
        https://learn.microsoft.com/en-us/graph/api/signin-list
    Sign-in log activity details:
        https://learn.microsoft.com/en-us/entra/identity/monitoring-health/concept-sign-in-log-activity-details
    Graph API throttling:
        https://learn.microsoft.com/en-us/graph/throttling
#>

[CmdletBinding()]
param(
    [int]$Days = 7,
    [string]$OutputPath = ".\failed_signins.csv",
    [int]$TopN = 10
)

# Connect
Write-Host "Connecting to Microsoft Graph..." -ForegroundColor Cyan
Connect-MgGraph -Scopes "AuditLog.Read.All" -ErrorAction Stop

$since = (Get-Date).ToUniversalTime().AddDays(-$Days).ToString("yyyy-MM-ddTHH:mm:ssZ")
Write-Host "Fetching failed sign-ins since $since..." -ForegroundColor Cyan

# Build the filter — errorCode 0 = success, anything else = failure
$filter = "createdDateTime ge $since and status/errorCode ne 0"

# Retry wrapper for Graph throttling (429)
function Invoke-MgWithRetry {
    param([scriptblock]$ScriptBlock, [int]$MaxRetries = 5)
    $retries = 0
    while ($true) {
        try {
            return & $ScriptBlock
        }
        catch {
            $statusCode = $_.Exception.Response?.StatusCode
            if ($statusCode -eq 429 -and $retries -lt $MaxRetries) {
                $retryAfter = [int]($_.Exception.Response.Headers["Retry-After"] ?? [Math]::Pow(2, $retries + 1))
                Write-Warning "Graph API throttled. Retrying in ${retryAfter}s... (attempt $($retries + 1)/$MaxRetries)"
                Start-Sleep -Seconds $retryAfter
                $retries++
            }
            else {
                throw
            }
        }
    }
}

$signIns = Invoke-MgWithRetry {
    Get-MgAuditLogSignIn -Filter $filter -All `
        -Select "userDisplayName,userPrincipalName,ipAddress,createdDateTime,status,location,clientAppUsed,appDisplayName,conditionalAccessStatus" `
        -ErrorAction Stop
}

Write-Host "Total failed sign-ins: $($signIns.Count)" -ForegroundColor $(if ($signIns.Count -gt 100) { "Yellow" } else { "Green" })

if ($signIns.Count -eq 0) {
    Write-Host "No failed sign-ins found in the specified period." -ForegroundColor Green
    Disconnect-MgGraph | Out-Null
    exit 0
}

# Parse into flat objects
$results = $signIns | ForEach-Object {
    [PSCustomObject]@{
        Timestamp             = $_.CreatedDateTime.ToString("yyyy-MM-dd HH:mm:ss")
        UserDisplayName       = $_.UserDisplayName
        UserPrincipalName     = $_.UserPrincipalName
        IpAddress             = $_.IpAddress
        Country               = $_.Location?.CountryOrRegion
        City                  = $_.Location?.City
        ErrorCode             = $_.Status?.ErrorCode
        FailureReason         = $_.Status?.FailureReason
        ClientApp             = $_.ClientAppUsed
        AppName               = $_.AppDisplayName
        ConditionalAccess     = $_.ConditionalAccessStatus
    }
}

# Console summary
Write-Host "`nTop $TopN accounts with most failures:" -ForegroundColor Cyan
$results | Group-Object UserPrincipalName |
    Sort-Object Count -Descending |
    Select-Object -First $TopN |
    ForEach-Object { Write-Host ("  {0,-45} {1,4} attempts" -f $_.Name, $_.Count) }

Write-Host "`nTop source countries:" -ForegroundColor Cyan
$results | Where-Object { $_.Country } |
    Group-Object Country |
    Sort-Object Count -Descending |
    Select-Object -First 5 |
    ForEach-Object { Write-Host ("  {0,-30} {1,4}" -f $_.Name, $_.Count) }

Write-Host "`nTop error codes:" -ForegroundColor Cyan
$results | Group-Object ErrorCode |
    Sort-Object Count -Descending |
    Select-Object -First 5 |
    ForEach-Object { Write-Host ("  {0,-15} {1,4}  {2}" -f $_.Name, $_.Count, ($_.Group[0].FailureReason)) }

# Flag legacy auth attempts
$legacyAuth = $results | Where-Object {
    $_.ClientApp -match "Exchange ActiveSync|IMAP|POP3|SMTP|Other clients"
}
if ($legacyAuth.Count -gt 0) {
    Write-Host "`n⚠  Legacy auth attempts detected: $($legacyAuth.Count)" -ForegroundColor Yellow
    Write-Host "   These bypass Conditional Access — consider blocking at protocol level." -ForegroundColor Yellow
}

# Export
$results | Export-Csv -Path $OutputPath -NoTypeInformation -Encoding UTF8
Write-Host "`nReport written to: $OutputPath" -ForegroundColor Green

Disconnect-MgGraph | Out-Null
Write-Host "Done." -ForegroundColor Green
