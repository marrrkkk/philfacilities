<#
.SYNOPSIS
  Installs (or removes) the Windows scheduled task that keeps the hosted
  Heroku projection current with the canonical local database.

.DESCRIPTION
  The canonical database only exists on this machine, so GitHub Actions
  cannot rebuild the public projection. This task runs
  scripts/auto_publish.sh inside WSL four times a day; the script itself
  decides whether HEAD (or curated data inputs) moved since the last
  successful publish and only then finalizes data, rebuilds the projection
  dump, and dispatches the publish-heroku workflow.

.PARAMETER TaskName
  Scheduled task name. Default: "PhilFacilities Auto Publish".

.PARAMETER Distro
  WSL distribution to run the script in. Defaults to the first listed distro.

.PARAMETER Unregister
  Remove the scheduled task instead of installing it.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-auto-publish.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-auto-publish.ps1 -Unregister
#>
[CmdletBinding()]
param(
    [string]$TaskName = "PhilFacilities Auto Publish",
    [string]$RunnerTaskName = "PhilFacilities Runner",
    [string]$Distro = "",
    [switch]$Unregister,
    [switch]$Runner
)

$ErrorActionPreference = "Stop"

if ($Unregister) {
    $nameToRemove = if ($Runner) { $RunnerTaskName } else { $TaskName }
    Unregister-ScheduledTask -TaskName $nameToRemove -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$nameToRemove'."
    exit 0
}

# Repo root is the parent of this script's folder; convert C:\... to /mnt/c/...
$repoWin = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$drive = $repoWin.Substring(0, 1).ToLowerInvariant()
$wslPath = "/mnt/$drive/" + ($repoWin.Substring(3) -replace "\\", "/")
$scriptWslPath = "$wslPath/scripts/auto_publish.sh"

if (-not $Distro) {
    # wsl.exe list output arrives UTF-16-ish with embedded nulls; strip them,
    # then prefer the first distro that actually has the toolchain (uv).
    $candidates = (wsl.exe --list --quiet) |
        ForEach-Object { $_.Replace([string][char]0, "").Trim() } |
        Where-Object { $_ }
    foreach ($candidate in $candidates) {
        wsl.exe -d $candidate -e bash -lc "command -v uv >/dev/null 2>&1"
        if ($LASTEXITCODE -eq 0) {
            $Distro = $candidate
            break
        }
    }
    if (-not $Distro) {
        $Distro = $candidates | Select-Object -First 1
    }
}
if (-not $Distro) {
    throw "No WSL distribution found. Install one or pass -Distro."
}

if ($Runner) {
    # Long-running GitHub runner (scripts/install-self-hosted-runner.sh) kept
    # alive by this task; the blocking wsl.exe process also keeps the VM up.
    $runnerAction = New-ScheduledTaskAction -Execute "wsl.exe" `
        -Argument "-d $Distro -e bash -lc `"cd ~/actions-runner-philfacilities && exec ./run.sh`""
    $runnerTrigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $runnerSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
        -ExecutionTimeLimit (New-TimeSpan -Days 3650) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $RunnerTaskName -Action $runnerAction `
        -Trigger $runnerTrigger -Settings $runnerSettings -Force | Out-Null
    Start-ScheduledTask -TaskName $RunnerTaskName
    Write-Host "Installed and started runner task '$RunnerTaskName' (distro: $Distro)."
    Write-Host "Remove it with: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-auto-publish.ps1 -Runner -Unregister"
    exit 0
}

$action = New-ScheduledTaskAction -Execute "wsl.exe" `
    -Argument "-d $Distro -e bash `"$scriptWslPath`""

# Every six hours at :17 past 03/09/15/21 (kept off the hour to avoid
# colliding with hourly jobs; the script logs every run regardless).
$triggers = @("03:17", "09:17", "15:17", "21:17") | ForEach-Object {
    New-ScheduledTaskTrigger -Daily -At $_
}

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers `
    -Settings $settings -Force | Out-Null

Write-Host "Installed scheduled task '$TaskName'."
Write-Host "  WSL distro : $Distro"
Write-Host "  Script     : $scriptWslPath"
Write-Host "  Schedule   : daily 03:17, 09:17, 15:17, 21:17 (local time)"
Write-Host "  Log        : var\reports\auto-publish.log (in the repo)"
Write-Host ""
Write-Host "Run it once now with:"
Write-Host "  Start-ScheduledTask -TaskName `"$TaskName`""
Write-Host "Remove it with:"
Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-auto-publish.ps1 -Unregister"
