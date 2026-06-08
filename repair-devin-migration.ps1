# Close Devin completely before running this script from normal PowerShell.
# It backs up the incomplete Devin profile, then lets Devin re-run migration
# from the still-existing Windsurf profile on next launch.

$ErrorActionPreference = "Stop"

$running = Get-Process | Where-Object {
    $_.ProcessName -in @("Devin", "devin") -or
    ($_.Path -and $_.Path.StartsWith("$env:USERPROFILE\.devin", [System.StringComparison]::OrdinalIgnoreCase))
}

if ($running) {
    Write-Host "Devin is still running. Close all Devin windows first, then run this script again."
    $running | Select-Object Id, ProcessName, Path | Format-Table -AutoSize
    exit 1
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupRoot = Join-Path $env:USERPROFILE "Desktop\devin-reset-backup-$stamp"
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

$targets = @(
    @{ Source = Join-Path $env:APPDATA "devin"; Name = "AppData-Roaming-devin" },
    @{ Source = Join-Path $env:USERPROFILE ".devin"; Name = "UserProfile-.devin" }
)

foreach ($target in $targets) {
    if (Test-Path -LiteralPath $target.Source) {
        Move-Item -LiteralPath $target.Source -Destination (Join-Path $backupRoot $target.Name)
    }
}

Write-Host "Moved current Devin profile to:"
Write-Host $backupRoot
Write-Host ""
Write-Host "Now start Devin again. It should migrate from:"
Write-Host "  $env:APPDATA\Windsurf"
Write-Host "  $env:USERPROFILE\.windsurf"
