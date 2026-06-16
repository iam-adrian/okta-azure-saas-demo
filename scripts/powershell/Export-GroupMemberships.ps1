<#
.SYNOPSIS
    Exports all Microsoft Entra ID group memberships to a CSV file.

.DESCRIPTION
    Connects to Microsoft Graph, retrieves every group and its members,
    and writes the results to a CSV for access review purposes.
    Flags disabled accounts that are still group members.

.PARAMETER OutputPath
    Path for the output CSV. Defaults to .\entra_group_memberships.csv

.EXAMPLE
    .\Export-GroupMemberships.ps1
    .\Export-GroupMemberships.ps1 -OutputPath C:\Reports\groups.csv

.NOTES
    Requires: Microsoft.Graph PowerShell module
    Scopes:   Group.Read.All, User.Read.All

    Install module:
        Install-Module Microsoft.Graph -Scope CurrentUser -Force

    Microsoft Graph PowerShell reference:
        https://learn.microsoft.com/en-us/powershell/microsoftgraph/get-started
    Get-MgGroupMember cmdlet:
        https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.groups/get-mggroupmember
#>

[CmdletBinding()]
param(
    [string]$OutputPath = ".\entra_group_memberships.csv"
)

# Ensure module is available
if (-not (Get-Module -ListAvailable -Name Microsoft.Graph.Groups)) {
    Write-Host "Installing Microsoft.Graph module..." -ForegroundColor Yellow
    Install-Module Microsoft.Graph -Scope CurrentUser -Force -ErrorAction Stop
}

# Connect with required scopes
Write-Host "Connecting to Microsoft Graph..." -ForegroundColor Cyan
Connect-MgGraph -Scopes "Group.Read.All", "User.Read.All" -ErrorAction Stop

$results = [System.Collections.Generic.List[PSCustomObject]]::new()
$errorLog = [System.Collections.Generic.List[PSCustomObject]]::new()

Write-Host "Retrieving all groups..." -ForegroundColor Cyan
$groups = Get-MgGroup -All -Select "Id,DisplayName,GroupTypes,SecurityEnabled,MailEnabled" -ErrorAction Stop
Write-Host "Found $($groups.Count) groups. Enumerating members..." -ForegroundColor Cyan

$i = 0
foreach ($group in $groups) {
    $i++
    Write-Progress -Activity "Processing groups" `
        -Status "$i / $($groups.Count): $($group.DisplayName)" `
        -PercentComplete (($i / $groups.Count) * 100)

    try {
        $members = Get-MgGroupMember -GroupId $group.Id -All -ErrorAction Stop

        if ($members.Count -eq 0) {
            # Include empty groups for hygiene visibility
            $results.Add([PSCustomObject]@{
                GroupName         = $group.DisplayName
                GroupId           = $group.Id
                GroupType         = if ($group.SecurityEnabled) { "Security" } else { "M365" }
                UserDisplayName   = "(no members)"
                UserPrincipalName = ""
                UserId            = ""
                AccountEnabled    = ""
                MemberCount       = 0
                Flag              = ""
            })
            continue
        }

        foreach ($member in $members) {
            try {
                $user = Get-MgUser -UserId $member.Id `
                    -Select "DisplayName,UserPrincipalName,AccountEnabled,Id" `
                    -ErrorAction Stop

                $flag = ""
                if ($user.AccountEnabled -eq $false) {
                    $flag = "DISABLED_ACCOUNT_IN_GROUP"
                }

                $results.Add([PSCustomObject]@{
                    GroupName         = $group.DisplayName
                    GroupId           = $group.Id
                    GroupType         = if ($group.SecurityEnabled) { "Security" } else { "M365" }
                    UserDisplayName   = $user.DisplayName
                    UserPrincipalName = $user.UserPrincipalName
                    UserId            = $user.Id
                    AccountEnabled    = $user.AccountEnabled
                    MemberCount       = $members.Count
                    Flag              = $flag
                })
            }
            catch {
                # Member may be a service principal or group (not a user)
                $errorLog.Add([PSCustomObject]@{
                    GroupName = $group.DisplayName
                    MemberId  = $member.Id
                    Error     = $_.Exception.Message
                })
            }
        }
    }
    catch {
        Write-Warning "Could not enumerate members of group '$($group.DisplayName)': $_"
    }
}

Write-Progress -Activity "Processing groups" -Completed

# Export results
$results | Export-Csv -Path $OutputPath -NoTypeInformation -Encoding UTF8
Write-Host "`nExported $($results.Count) rows to: $OutputPath" -ForegroundColor Green

# Summary
$flagged = $results | Where-Object { $_.Flag -eq "DISABLED_ACCOUNT_IN_GROUP" }
if ($flagged.Count -gt 0) {
    Write-Host "`n⚠  Security finding: $($flagged.Count) disabled accounts still in groups:" -ForegroundColor Yellow
    $flagged | Select-Object GroupName, UserPrincipalName | Format-Table -AutoSize
}

$emptyGroups = $results | Where-Object { $_.UserDisplayName -eq "(no members)" }
if ($emptyGroups.Count -gt 0) {
    Write-Host "ℹ  Empty groups (candidates for cleanup): $($emptyGroups.Count)" -ForegroundColor Cyan
}

# Disconnect
Disconnect-MgGraph | Out-Null
Write-Host "Done." -ForegroundColor Green
