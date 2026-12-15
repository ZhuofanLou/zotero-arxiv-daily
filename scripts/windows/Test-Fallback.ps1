$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'Fallback.Core.psm1') -Force
$cases = 0
function Expect([string]$Name, [string]$Expected, [hashtable]$Options) {
    $actual = Get-FallbackDecision @Options
    if ($actual.action -ne $Expected) { throw "$Name expected $Expected, got $($actual.action)" }
    $script:cases++
}
$morning = [DateTimeOffset]::Parse('2026-12-15T02:30:00Z')
$active = [pscustomobject]@{ id = 1; status = 'in_progress'; conclusion = $null; created_at = '2026-12-15T00:00:00Z' }
$queued = [pscustomobject]@{ id = 2; status = 'queued'; conclusion = $null; created_at = '2026-12-14T23:59:00Z' }
$success = [pscustomobject]@{ id = 3; status = 'completed'; conclusion = 'success'; created_at = '2026-12-15T00:00:00Z' }
$failed = [pscustomobject]@{ id = 4; status = 'completed'; conclusion = 'failure'; created_at = '2026-12-15T00:00:00Z' }
Expect 'accepted mail' delivered @{ Now = $morning; ReceiptFound = $true }
Expect 'running' running @{ Now = $morning; Runs = @($active) }
Expect 'queued from yesterday' running @{ Now = $morning; Runs = @($queued) }
Expect 'successful without receipt' completed @{ Now = $morning; Runs = @($success) }
Expect 'failed can retry' dispatch @{ Now = $morning; Runs = @($failed) }
Expect 'missing schedule' dispatch @{ Now = $morning }
Expect 'give GitHub time' grace @{ Now = [DateTimeOffset]::Parse('2026-12-15T08:01:00+08:00') }
Expect 'no duplicate after lost response' cooldown @{ Now = $morning; AttemptDay = '2026-12-15'; LastAttemptUtc = '2026-12-15T02:00:00Z'; Attempts = 1 }
Expect 'retry after cooldown' dispatch @{ Now = $morning; AttemptDay = '2026-12-15'; LastAttemptUtc = '2026-12-15T00:00:00Z'; Attempts = 1 }
Expect 'bounded cost' limit @{ Now = $morning; AttemptDay = '2026-12-15'; Attempts = 3 }
Expect 'daily counter reset' dispatch @{ Now = $morning; AttemptDay = '2026-12-14'; Attempts = 3 }
Expect 'before Beijing day boundary belongs to yesterday' completed @{ Now = [DateTimeOffset]::Parse('2026-12-16T07:50:00+08:00'); Runs = @($success) }
Expect 'new Beijing delivery window' dispatch @{ Now = [DateTimeOffset]::Parse('2026-12-16T08:30:00+08:00'); Runs = @($success) }
Write-Output "$cases fallback decision checks passed."
