[CmdletBinding()]
param(
    [string]$ConfigPath,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
if (-not $ConfigPath) { $ConfigPath = Join-Path $PSScriptRoot 'config.json' }
Import-Module (Join-Path $PSScriptRoot 'Fallback.Core.psm1') -Force
$mutex = New-Object System.Threading.Mutex($false, 'Local\ZoteroArxivDailyFallback')
$locked = $false
$exitCode = 0
try {
    $locked = $mutex.WaitOne(0)
    if (-not $locked) { exit 0 }
    $config = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
    if ($config.repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' -or
        $config.workflow -notmatch '^[A-Za-z0-9_.-]+\.yml$' -or
        $config.branch -notmatch '^[A-Za-z0-9_./-]+$') { throw 'Invalid repository, branch, or workflow.' }
    $statePath = Join-Path $PSScriptRoot 'status.json'
    $logPath = Join-Path $PSScriptRoot 'fallback.log'
    function Write-FallbackLog([string]$Message) {
        if ((Test-Path -LiteralPath $logPath) -and (Get-Item -LiteralPath $logPath).Length -gt 1MB) {
            Move-Item -LiteralPath $logPath -Destination "$logPath.previous" -Force
        }
        Add-Content -LiteralPath $logPath -Value ("{0} {1}" -f [DateTimeOffset]::Now.ToString('o'), $Message) -Encoding UTF8
        Write-Output $Message
    }
    $now = [DateTimeOffset]::UtcNow
    $day = $now.ToString('yyyy-MM-dd')
    $state = [ordered]@{ repository = $config.repository; day = $day; attempts = 0; lastAttemptUtc = ''; lastCheckUtc = $now.ToString('o'); outcome = ''; message = ''; runId = $null }
    if (Test-Path -LiteralPath $statePath) {
        $previous = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        if ($previous.day -eq $day -and $previous.repository -eq $config.repository) {
            $state.attempts = [int]$previous.attempts
            $state.lastAttemptUtc = [string]$previous.lastAttemptUtc
        }
    }
    function Save-FallbackState {
        $tempPath = "$statePath.$PID.tmp"
        $state | ConvertTo-Json | Set-Content -LiteralPath $tempPath -Encoding UTF8
        Move-Item -LiteralPath $tempPath -Destination $statePath -Force
    }
    try {
        $repo = $config.repository
        $receipt = "daily-sent-$day"
        $artifacts = Invoke-GhApi $config.ghPath @('api', "repos/$repo/actions/artifacts?name=$receipt&per_page=100") | ConvertFrom-Json
        $found = @($artifacts.artifacts | Where-Object { $_.name -eq $receipt -and -not $_.expired }).Count -gt 0
        $runs = @()
        if (-not $found) {
            $reply = Invoke-GhApi $config.ghPath @('api', "repos/$repo/actions/workflows/$($config.workflow)/runs?branch=$($config.branch)&per_page=100") | ConvertFrom-Json
            $runs = @($reply.workflow_runs)
        }
        $decision = Get-FallbackDecision -Now $now -ReceiptFound $found -Runs $runs -AttemptDay $state.day -Attempts $state.attempts -LastAttemptUtc $state.lastAttemptUtc
        $state.outcome = $decision.action
        $state.message = $decision.reason
        $state.runId = $decision.runId
        if ($decision.action -eq 'dispatch') {
            if ($DryRun) {
                $state.outcome = 'dry_run'
            } else {
                # Save before POST: a lost response must not immediately submit again.
                $state.attempts++
                $state.lastAttemptUtc = $now.ToString('o')
                $state.outcome = 'dispatch_pending'
                Save-FallbackState
                [void](Invoke-GhApi $config.ghPath @('api', '--method', 'POST', "repos/$repo/actions/workflows/$($config.workflow)/dispatches", '-f', "ref=$($config.branch)"))
                $state.outcome = 'dispatched'
                $state.message = 'GitHub accepted the dispatch request. Cloud execution still needs to complete.'
            }
        }
    } catch {
        $state.outcome = if ($_.Exception.Message -match '^ACTIONS_DISABLED:') { 'actions_disabled' } else { 'check_failed' }
        $state.message = $_.Exception.Message
        $exitCode = 2
    }
    Save-FallbackState
    Write-FallbackLog "$($state.day) $($state.outcome): $($state.message)"
} catch {
    Write-Error $_.Exception.Message
    $exitCode = 2
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
exit $exitCode
