Set-StrictMode -Version Latest

function Get-FallbackDecision {
    [CmdletBinding()]
    param(
        [DateTimeOffset]$Now = [DateTimeOffset]::UtcNow,
        [bool]$ReceiptFound = $false,
        [object[]]$Runs = @(),
        [string]$AttemptDay = '',
        [int]$Attempts = 0,
        [string]$LastAttemptUtc = '',
        [int]$GraceMinutes = 17,
        [int]$RetryMinutes = 90,
        [int]$MaxDispatches = 3
    )
    $utc = $Now.ToUniversalTime()
    $day = $utc.ToString('yyyy-MM-dd')
    $action = 'dispatch'
    $reason = 'No accepted delivery or active daily workflow.'
    $runId = $null
    if ($ReceiptFound) {
        $action = 'delivered'; $reason = 'GitHub has the SMTP acceptance receipt.'
    } else {
        $active = @($Runs | Where-Object { $_.status -ne 'completed' })
        $successful = @($Runs | Where-Object {
            $_.status -eq 'completed' -and $_.conclusion -eq 'success' -and
            ([DateTimeOffset]::Parse($_.created_at).UtcDateTime.Date -eq $utc.UtcDateTime.Date)
        })
        if ($active.Count -gt 0) {
            $action = 'running'; $reason = 'A daily workflow is already queued or running.'; $runId = $active[0].id
        } elseif ($successful.Count -gt 0) {
            $action = 'completed'; $reason = 'A daily workflow succeeded in this delivery window.'; $runId = $successful[0].id
        } elseif ($utc.UtcDateTime.TimeOfDay.TotalMinutes -lt $GraceMinutes) {
            $action = 'grace'; $reason = 'Waiting for the 08:00 Beijing schedule to start.'
        } elseif ($AttemptDay -eq $day -and $Attempts -ge $MaxDispatches) {
            $action = 'limit'; $reason = 'Reached the local daily dispatch limit.'
        } elseif ($AttemptDay -eq $day -and $LastAttemptUtc -and
                  ($utc - [DateTimeOffset]::Parse($LastAttemptUtc)).TotalMinutes -lt $RetryMinutes) {
            $action = 'cooldown'; $reason = 'Waiting before another dispatch; an earlier response may have been lost.'
        }
    }
    [pscustomobject]@{ day = $day; action = $action; reason = $reason; runId = $runId }
}

function ConvertTo-ProcessArgument {
    param([AllowEmptyString()][string]$Value)
    # CommandLineToArgvW quoting, including backslashes before quotes and at the end.
    '"' + ([regex]::Replace([regex]::Replace($Value, '(\\*)"', '$1$1\"'), '(\\+)$', '$1$1')) + '"'
}

function Invoke-GhApi {
    [CmdletBinding()]
    param([string]$GhPath, [string[]]$Arguments, [int]$TimeoutSeconds = 35)
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $GhPath
    $info.Arguments = (($Arguments | ForEach-Object { ConvertTo-ProcessArgument $_ }) -join ' ')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.EnvironmentVariables['GH_PROMPT_DISABLED'] = '1'
    $info.EnvironmentVariables['GH_NO_UPDATE_NOTIFIER'] = '1'
    $info.EnvironmentVariables['NO_COLOR'] = '1'
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $info
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill()
            $process.WaitForExit()
            throw 'GitHub API request timed out. A dispatch may have been accepted; wait for the cooldown.'
        }
        $output = $stdout.GetAwaiter().GetResult()
        $errorText = $stderr.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) {
            # Keep credential errors and response bodies out of persistent logs.
            if ($errorText -match 'Actions has been disabled for this repository') { throw 'ACTIONS_DISABLED: Re-enable workflows on the repository Actions page.' }
            if ($errorText -match 'HTTP 401|authentication token|gh auth login') { throw 'GitHub CLI authentication is unavailable. Sign in with gh auth login.' }
            if ($errorText -match 'HTTP (\d{3})') { throw "GitHub API returned HTTP $($Matches[1])." }
            throw 'GitHub API request failed. Check the network and GitHub CLI login.'
        }
        return $output
    } finally { $process.Dispose() }
}

Export-ModuleMember -Function Get-FallbackDecision, Invoke-GhApi
