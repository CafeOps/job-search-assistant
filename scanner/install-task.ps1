# Registers a Windows scheduled task that runs the scan every day. Works in Windows PowerShell 5.1.
# Usage (from the kit folder):  powershell -ExecutionPolicy Bypass -File scanner\install-task.ps1 -Time 07:00
#   -Mail smtp|claude|codex|none   mail method; omit it to use config email.mode, else smtp. claude needs a
#                             mail connector already set up in that app. codex no longer sends. none = digest
#                             file only. See the run.ps1 header for details.
#   -Python <path>            use this python.exe instead of detecting one
#   -DataDir <path>           the user's data folder (default: JOBHUNT_DATA_DIR, then the saved choice from
#                             tools\setup_check.py --data-dir). Its absolute path is baked into the task.
#   -RunNow                   also run the scan once right after registering (it sends a REAL email)
#   -Uninstall                remove the task
param(
  [string]$Time = '07:00',
  [ValidateSet('', 'smtp', 'claude', 'codex', 'none')][string]$Mail = '',
  [string]$Python = '',
  [string]$DataDir = '',
  [switch]$RunNow,
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$taskName = 'Job Search Assistant - daily scan'
if ($Uninstall) {
  if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Host "Removed the '$taskName' task."
  } else {
    Write-Host "There is no '$taskName' task. Nothing to remove."
  }
  return
}
if ($Time -notmatch '^([01]?\d|2[0-3]):[0-5]\d$') { throw 'The time must look like 07:00 (24-hour clock).' }

$root = Split-Path $PSScriptRoot -Parent
$run = Join-Path $PSScriptRoot 'run.ps1'

# Only the kit's own scripts are unblocked (files from a zip carry a "downloaded from the internet" mark).
Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.ps1' | Unblock-File -ErrorAction SilentlyContinue

# Find a Python that will still be there tomorrow: version 3.9 or newer, and not one that lives inside another app
# (WindowsApps paths change when that app updates). The Microsoft Store stub prints nothing, so it fails the test too.
function Test-Python([string]$exe, [string[]]$pre) {
  try { $r = & $exe @pre -c 'import sys; print(sys.executable if sys.version_info >= (3, 9) else 0)' 2>$null } catch { return $null }
  $found = "$r".Trim()
  if ($LASTEXITCODE -eq 0 -and $found -and (Test-Path -LiteralPath $found) -and $found -notmatch '\\WindowsApps\\') { return $found }
  return $null
}
function Resolve-Python {
  if ($Python) { return (Test-Python $Python @()) }
  if (Get-Command py -ErrorAction SilentlyContinue) { $p = Test-Python 'py' @('-3'); if ($p) { return $p } }
  foreach ($c in @(Get-Command python -All -ErrorAction SilentlyContinue)) { $p = Test-Python $c.Source @(); if ($p) { return $p } }
  return $null
}
$py = Resolve-Python
if (-not $py) { throw 'No Python 3.9 or newer that a schedule can rely on. (The one from the Microsoft Store moves with every update.) Install the one from python.org, nothing to tick, and run this again.' }
Write-Host "Using Python: $py"

# Resolve the data folder to an ABSOLUTE path now, so the scheduled job never depends on the environment later.
if (-not $DataDir) { $DataDir = $env:JOBHUNT_DATA_DIR }
if (-not $DataDir) {
  $saved = Join-Path $env:APPDATA 'job-search-assistant\config.json'
  if (Test-Path $saved) { try { $DataDir = (Get-Content $saved -Raw -Encoding utf8 | ConvertFrom-Json).data_dir } catch { $DataDir = '' } }
}
if (-not $DataDir) { $DataDir = Join-Path $root 'profile' }
New-Item -ItemType Directory -Force $DataDir | Out-Null
$DataDir = (Resolve-Path -LiteralPath $DataDir).Path
if ($DataDir.EndsWith('\')) { $DataDir += '.' }   # "D:\" would swallow the closing quote in the task's arguments
Write-Host "Data folder: $DataDir"

$mailArg = if ($Mail) { " -Mail $Mail" } else { '' }
$shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'   # present on every Windows
$arg = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$run`"$mailArg -Python `"$py`" -DataDir `"$DataDir`""
$action = New-ScheduledTaskAction -Execute $shell -Argument $arg -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]$Time)
# StartWhenAvailable: if the PC was off at the time, run when it comes back. Battery is allowed (laptops).
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null

$mode = $Mail
if (-not $mode) { try { $mode = (Get-Content -LiteralPath (Join-Path $DataDir 'scanner-config.json') -Raw -Encoding utf8 | ConvertFrom-Json).email.mode } catch { $mode = '' } }
if ($mode -eq 'codex') { Write-Warning 'codex no longer sends the email. Set up the app password with tools/email_setup.py, then run this again with -Mail smtp.' }

if (-not $RunNow) {
  Write-Host "Registered '$taskName' daily at $Time. To test now (this sends a real email): re-run this script with -RunNow"
  return
}
Write-Host "Registered '$taskName' daily at $Time. Running it once now to check it works..."
Start-ScheduledTask -TaskName $taskName
$deadline = (Get-Date).AddMinutes(40)   # a full scan reads slowly on purpose
do {
  Start-Sleep -Seconds 5
  $state = (Get-ScheduledTask -TaskName $taskName).State
} while ($state -eq 'Running' -and (Get-Date) -lt $deadline)
$info = Get-ScheduledTaskInfo -TaskName $taskName
if ($state -eq 'Running') {
  Write-Host "Still running after 40 minutes. Read the newest .log file in $DataDir\scan\out\ for the progress."
} elseif ($info.LastTaskResult -eq 0) {
  Write-Host 'Test run finished with result 0 (success). Check your inbox for the digest.'
} else {
  Write-Host "Test run finished with result $($info.LastTaskResult). Read the newest .log file in $DataDir\scan\out\ to see why."
}
