$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
$ready = $false
try {
    $result = Invoke-RestMethod 'http://127.0.0.1:8000/health/ready' -TimeoutSec 2
    $ready = $result.status -eq 'ready'
} catch { }
if (-not $ready) { & (Join-Path $PSScriptRoot 'start-native.ps1') }
Start-Process 'http://localhost:8000/'
