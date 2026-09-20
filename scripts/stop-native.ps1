$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $projectRoot 'work'
$pidFile = Join-Path $runtime 'api.pid'
foreach ($name in @('outbox.pid')) {
    $workerFile = Join-Path $runtime $name
    if (Test-Path $workerFile) {
        $workerPid = [int](Get-Content $workerFile)
        $worker = Get-CimInstance Win32_Process -Filter "ProcessId = $workerPid"
        if ($worker -and $worker.ExecutablePath.StartsWith($projectRoot, [StringComparison]::OrdinalIgnoreCase)) { Stop-Process -Id $workerPid }
        Remove-Item -LiteralPath $workerFile -ErrorAction SilentlyContinue
    }
}
if (Test-Path $pidFile) {
    $apiPid = [int](Get-Content $pidFile)
    $process = Get-CimInstance Win32_Process -Filter "ProcessId = $apiPid"
    if ($process -and $process.CommandLine -like '*uvicorn*app.main:app*' -and $process.ExecutablePath.StartsWith($projectRoot, [StringComparison]::OrdinalIgnoreCase)) {
        Get-CimInstance Win32_Process -Filter "ParentProcessId = $apiPid" | Where-Object { $_.CommandLine -like '*uvicorn*app.main:app*' } | ForEach-Object { Stop-Process -Id $_.ProcessId }
        Stop-Process -Id $apiPid
    }
}
& (Join-Path $runtime 'pgsql/bin/pg_ctl.exe') -D (Join-Path $runtime 'pgdata') -m fast -w stop
