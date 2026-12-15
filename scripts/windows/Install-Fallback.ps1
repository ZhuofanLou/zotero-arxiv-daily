[CmdletBinding()]
param(
    [string]$Repository = 'ZhuofanLou/zotero-arxiv-daily',
    [string]$InstallDirectory = (Join-Path $env:LOCALAPPDATA 'ZoteroArxivDaily')
)
$ErrorActionPreference = 'Stop'
if ($Repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw 'Invalid repository.' }
$ghPath = (Get-Command gh.exe -ErrorAction Stop).Source
$powershellPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$taskName = 'ZoteroArxivDaily-Fallback'
$description = "Checks SMTP receipts for $Repository and dispatches only missed daily runs. No local mail or model credentials."
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Description -ne $description) { throw 'The task name is already used by a different configuration.' }
[void](New-Item -ItemType Directory -Path $InstallDirectory -Force)
foreach ($file in @('Check-Daily.ps1', 'Fallback.Core.psm1')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination (Join-Path $InstallDirectory $file) -Force
}
@{ repository = $Repository; workflow = 'main.yml'; branch = 'main'; ghPath = $ghPath } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $InstallDirectory 'config.json') -Encoding UTF8
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$start = [DateTimeOffset]::Now.ToString('yyyy-MM-dd') + 'T08:17:00+08:00'
function Escape-Xml([string]$Value) { [Security.SecurityElement]::Escape($Value) }
$command = Escape-Xml $powershellPath
$arguments = Escape-Xml ('-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}"' -f (Join-Path $InstallDirectory 'Check-Daily.ps1'))
$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>$(Escape-Xml $description)</Description></RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled><Delay>PT2M</Delay><UserId>$sid</UserId></LogonTrigger>
    <CalendarTrigger><Repetition><Interval>PT1H</Interval><Duration>P1D</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition><StartBoundary>$start</StartBoundary><Enabled>true</Enabled><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>$sid</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>PT4M</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>$command</Command><Arguments>$arguments</Arguments><WorkingDirectory>$(Escape-Xml $InstallDirectory)</WorkingDirectory></Exec></Actions>
</Task>
"@
[void](Register-ScheduledTask -TaskName $taskName -Xml $xml -Force)
Write-Output "Installed task $taskName in $InstallDirectory."
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State, Description
