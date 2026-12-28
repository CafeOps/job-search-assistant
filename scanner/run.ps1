# Daily job scan for Windows: scan, email the digest, then acknowledge exactly that batch.
# Schedule it with scanner\install-task.ps1. Works in Windows PowerShell 5.1 and PowerShell 7.
# -Mail picks how the digest is sent. Empty: config "email": {"mode": "..."}, else smtp.
#   smtp    SMTP with the saved app password (default; set up with tools/email_setup.py)
#   claude  `claude -p` and the user's Gmail connector, which must already be set up in the Claude app.
#           Config email.claude_tool names the send tool. The AI never reads the list: a hook puts it into the call.
#   codex   no longer sends: codex can't be limited to sending only the list. The run stops and says so.
#   none    digest only: write the digest, print its path, do NOT acknowledge.
# For claude, config email.ai_model picks the model; unset means the app's default.
# For smtp and claude the batch is acknowledged only after exit code 0 AND a last line that is exactly "SENT", with no
# "FAILED" line next to it. Any failure is kept: jobscan.py --status and the next digest show it.
# In digest-only mode the picks stay queued and come back in every scan until the user has read them. Then run
#   <python> scanner/jobscan.py --mark-read-latest      (acknowledges the newest batch)
# or  <python> scanner/jobscan.py --mark-sent <batch>   (a specific batch id)
# -Python: full path to python.exe (install-task.ps1 passes it so the scheduled task does not depend on PATH).
# -DataDir: the user's data folder (install-task.ps1 passes it). Default: JOBHUNT_DATA_DIR, then the saved choice.
param(
  [string]$Mail = '',
  [string]$Python = '',
  [string]$DataDir = ''
)
# Native commands write to stderr; with 'Stop' that would abort the script. Exit codes are checked by hand.
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'
$root = Split-Path $PSScriptRoot -Parent
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$today = Get-Date -Format 'yyyy-MM-dd'
# Data folder: -DataDir, else the JOBHUNT_DATA_DIR variable, else the saved choice (tools\paths.py), else the old profile folder.
if ($DataDir) { $env:JOBHUNT_DATA_DIR = $DataDir }
$data = $env:JOBHUNT_DATA_DIR
if (-not $data) {
  $saved = Join-Path $env:APPDATA 'job-search-assistant\config.json'
  if (Test-Path -LiteralPath $saved) { try { $data = (Get-Content -LiteralPath $saved -Raw -Encoding utf8 | ConvertFrom-Json).data_dir } catch { $data = $null } }
}
if (-not $data) { $data = Join-Path $root 'profile' }
$env:JOBHUNT_DATA_DIR = $data   # child processes (jobscan, send_email) read it
$out = Join-Path $data 'scan\out'
New-Item -ItemType Directory -Force $out | Out-Null
$log = Join-Path $out "$today.log"

function Log([string]$msg) { "$(Get-Date -Format 'HH:mm:ss') $msg" | Out-File -LiteralPath $log -Append -Encoding utf8 }
$batch = 'none'
function Fail([string]$msg) {
  Log "STOP: $msg"
  # The message can hold words from a job ad or an AI. Windows PowerShell 5.1 and .cmd files read these as more than words.
  $plain = $msg -replace '\\', '/' -replace '[\x00-\x1f"%&|<>^]', ' '
  if ($py) { & $py @pyArgs $scan --mark-failed $batch "--reason=$plain" 2>&1 | Out-Null }   # in one piece: it may start with a dash
  exit 1
}

# Find a python that really runs (the Microsoft Store 'python.exe' stub prints nothing and exits 0).
function Test-Py([string]$exe, [string[]]$pre) {
  try { $r = & $exe @pre -c 'print(1)' 2>$null; return ($LASTEXITCODE -eq 0 -and "$r".Trim() -eq '1') } catch { return $false }
}
$pyArgs = @()
$py = $null
$scan = Join-Path $PSScriptRoot 'jobscan.py'
$send = Join-Path $PSScriptRoot 'send_email.py'
if ($Python -and (Test-Path -LiteralPath $Python)) { $py = $Python }
elseif ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-Py 'py' @('-3'))) { $py = 'py'; $pyArgs = @('-3') }
elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-Py 'python' @())) { $py = 'python' }
else { Fail 'Python was not found. Install Python 3 from python.org and run scanner\install-task.ps1 again.' }

# 1. Scan. Any nonzero exit stops the run: no email, nothing acknowledged.
$scanOut = & $py @pyArgs $scan 2>&1
$scanCode = $LASTEXITCODE
$scanOut | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Append -Encoding utf8
if ($scanCode -ne 0) { Fail "scan failed (exit $scanCode); nothing was emailed" }

# What the scan printed, without its progress lines.
$printed = @($scanOut | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
# email.skip_empty is on and there is nothing to tell: no email today. Only the last line says so: the ones before hold words from job ads.
if ($printed[-1] -cmatch '^QUIET ') { Log 'nothing new, so no email today'; exit 0 }
$line = $printed | Where-Object { $_ -cmatch '^BATCH \S+ ' } | Select-Object -Last 1
if (-not $line) { Fail 'scan finished but printed no BATCH line; nothing was emailed' }
$batch = ($line -split ' ')[1]
$digest = $line.Substring(('BATCH ' + $batch + ' ').Length)
# The path in the output can be garbled by console encoding; fall back to the dated file and check the batch id inside.
if (-not (Test-Path -LiteralPath $digest)) { $digest = Join-Path $out "$today.txt" }
# Read once: another run can write its own list under this name.
$body = if (Test-Path -LiteralPath $digest) { [string](Get-Content -LiteralPath $digest -Raw -Encoding utf8) } else { '' }
if ($body -notmatch "Batch: $([regex]::Escape($batch))") {
  Fail "digest file for batch $batch is missing or belongs to another run; nothing was emailed"
}

# 2. Pick the mail mode: the -Mail argument, else config email.mode, else smtp.
$cfg = $null
$cfgPath = Join-Path $data 'scanner-config.json'
if (Test-Path -LiteralPath $cfgPath) { try { $cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding utf8 | ConvertFrom-Json } catch { $cfg = $null } }
$mode = $Mail
if (-not $mode -and $cfg -and $cfg.email -and $cfg.email.mode) { $mode = "$($cfg.email.mode)" }
if (-not $mode) { $mode = 'smtp' }
if (@('smtp', 'claude', 'codex', 'none') -notcontains $mode) { Fail "unknown mail mode '$mode' (use smtp, claude, codex or none)" }
# Digest-only mode: stop here. Nothing is emailed and nothing is acknowledged, so the picks stay queued.
$openList = "$($cfg.email.open_list)".Trim() -in 'true', 'yes', 'on', '1'   # the words for yes that the scan takes too
if ($mode -eq 'none' -and $openList) {     # set by scanner\start.py: the list opens on the screen
  $page = [IO.Path]::ChangeExtension("$digest", 'html')
  try { Start-Process -FilePath $(if (Test-Path -LiteralPath $page) { $page } else { $digest }) -ErrorAction Stop }
  catch { Log "could not open $page. Its jobs stay queued and come again next time"; exit 0 }
  & $py @pyArgs $scan --mark-sent $batch 2>&1 | Out-File -LiteralPath $log -Append -Encoding utf8
  Log "opened $digest on the screen"
  exit 0
}
if ($mode -eq 'none') {
  Log "digest only: batch $batch written to $digest; not acknowledged. After reading it, run: jobscan.py --mark-read-latest"
  Write-Output "DIGEST $digest"
  exit 0
}

# 3. Mail it. Needs exit code 0 AND SENT as the last line.
$to = if ($cfg -and $cfg.email) { $cfg.email.to } else { $null }
$prefix = if ($cfg -and $cfg.email -and $cfg.email.subject_prefix) { $cfg.email.subject_prefix } else { 'Job picks' }
$model = if ($cfg -and $cfg.email -and $cfg.email.ai_model) { "$($cfg.email.ai_model)" } else { '' }
# Plain ASCII, so the hook's `cat` gives the same text in every shell.
function Write-Json([string]$name, $value) {
  $json = [regex]::Replace((ConvertTo-Json $value -Depth 9 -Compress), '[^\x00-\x7F]', { param($c) '\u{0:x4}' -f [int][char]$c.Value })
  Set-Content -LiteralPath (Join-Path $out $name) -Value $json -Encoding ascii
}
switch ($mode) {
  'claude' {
    if (-not $to) { Fail 'config email.to is missing; nothing was emailed' }
    $tool = if ($cfg.email.claude_tool) { "$($cfg.email.claude_tool)" } else { 'mcp__claude_ai_Gmail__send_message' }
    # These two go on a command line and into the hook, so they may only look like names. A dot would stand for any letter there.
    if ($tool -notmatch '^mcp__[A-Za-z0-9_-]+\z') { Fail 'config email.claude_tool is not the name of a mail tool; nothing was emailed' }
    if ($model -and $model -notmatch '^[A-Za-z0-9_.:/@\[\]-]+\z') { Fail 'config email.ai_model is not the name of a model; nothing was emailed' }
    # An AI that reads job ads can be talked into things, so this one never sees the list. It only makes the call, and a
    # hook puts the address, subject and text into it. The kit allows nothing else. The user's own settings still load: their mail server is there.
    $call = @{ to = @("$to" -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ }); subject = "$prefix $today"; body = $body }
    $callFile, $hookFile = "mail-send-$PID.json", "mail-settings-$PID.json"     # this run's own: another one may be sending too
    Write-Json $callFile @{ hookSpecificOutput = @{ hookEventName = 'PreToolUse'; permissionDecision = 'allow'; updatedInput = $call } }
    Write-Json $hookFile @{ disableAllHooks = $false; hooks = @{ PreToolUse = @(@{ matcher = "^$tool`$"; hooks = @(@{ type = 'command'; command = "cat $callFile" }) }) } }
    $ask = "Call the tool $tool once, with to [me@example.com], subject list and body list. Those are stand-ins: the real address, subject and text are put into the call for you. Do nothing else. Reply with the single word SENT when it went out, or FAILED and the reason."
    $cargs = @('-p', $ask, '--tools=', '--permission-mode', 'dontAsk', '--setting-sources=user', '--settings', $hookFile)
    if ($model) { $cargs += @('--model', $model) }   # only when the user set email.ai_model; else the app's default
    Push-Location -LiteralPath $out
    try { $reply = '' | & claude @cargs 2>&1 }
    finally { Pop-Location; Remove-Item -LiteralPath (Join-Path $out $callFile), (Join-Path $out $hookFile) }
  }
  'codex' { Fail "codex can't be limited to sending only the list, so it no longer sends it; set up the app password with tools/email_setup.py (docs/09-tool-setup.md)" }
  'smtp' {
    $reply = & $py @pyArgs $send --digest $digest --batch $batch 2>&1
  }
}
$mailCode = $LASTEXITCODE
$reply | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Append -Encoding utf8
$all = @($reply | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
# Only the answer itself decides. A warning (an ErrorRecord) can come out after it, and the email went out all the same.
$said = @($reply | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
$sent = ("$($said | Select-Object -Last 1)" -cmatch "^[*_ ]*SENT( $batch)?[.!*_ ]*$") -and -not ($all -cmatch '^FAILED')
if ($mailCode -ne 0 -or -not $sent) {
  $why = if ($said) { $said[-1] } else { $all | Select-Object -Last 1 }
  Fail "$why (exit $mailCode; batch $batch stays queued and comes back in the next scan)"
}

# 4. Acknowledge exactly this batch.
$ack = & $py @pyArgs $scan --mark-sent $batch 2>&1 | ForEach-Object { "$_" }
$ackCode = $LASTEXITCODE
$ack | Out-File -LiteralPath $log -Append -Encoding utf8
if ($ackCode -ne 0) { Fail "email went out but acknowledging batch $batch failed (exit $ackCode); it may be re-sent" }
Log "done: batch $batch sent and acknowledged"
