param([string]$PostgresBin = '')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
$runtime = Join-Path $projectRoot 'work'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
if (-not $PostgresBin) { $PostgresBin = Join-Path $runtime 'pgsql/bin' }
if (-not (Test-Path (Join-Path $PostgresBin 'pg_ctl.exe'))) { throw 'PostgreSQL binaries missing. Supply -PostgresBin or extract binaries to work/pgsql.' }
if (-not (Test-Path '.env')) {
    $dbSecret = [guid]::NewGuid().ToString('N')
    $apiSecret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    "POSTGRES_PASSWORD=$dbSecret`nRISKGUARD_API_KEY=$apiSecret" | Set-Content '.env' -Encoding ascii
}
if (-not (Select-String -Path '.env' -Pattern '^RISKGUARD_ADMIN_PASSWORD=' -Quiet)) {
    $adminSecret = [guid]::NewGuid().ToString('N')
    Add-Content '.env' "`nRISKGUARD_ADMIN_USERNAME=admin`nRISKGUARD_ADMIN_PASSWORD=$adminSecret"
}
if (-not (Select-String -Path '.env' -Pattern '^RISKGUARD_MASTER_KEY=' -Quiet)) {
    $masterSecret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    Add-Content '.env' "`nRISKGUARD_MASTER_KEY=$masterSecret"
}
foreach ($line in Get-Content '.env') {
    if ($line -match '^([A-Z_]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process') }
}
$env:PGPASSWORD = $env:POSTGRES_PASSWORD
$data = Join-Path $runtime 'pgdata'
if (-not (Test-Path (Join-Path $data 'PG_VERSION'))) {
    $pwFile = Join-Path $runtime 'init-password.tmp'
    try {
        $env:POSTGRES_PASSWORD | Set-Content $pwFile -Encoding ascii
        & "$PostgresBin/initdb.exe" -D $data -U riskguard -E UTF8 --locale=C --auth=scram-sha-256 "--pwfile=$pwFile"
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL initialisation failed.' }
    } finally { if (Test-Path $pwFile) { Remove-Item -LiteralPath $pwFile } }
    Add-Content (Join-Path $data 'postgresql.conf') "`nlisten_addresses = '127.0.0.1'`nport = 55432"
}
& "$PostgresBin/pg_ctl.exe" -D $data status *> $null
if ($LASTEXITCODE -ne 0) {
    $pgArgs = @('-D', ('"' + $data + '"'), '-l', ('"' + (Join-Path $runtime 'postgres.log') + '"'), '-w', 'start')
    $pgProcess = Start-Process -FilePath "$PostgresBin/pg_ctl.exe" -ArgumentList $pgArgs -WindowStyle Hidden -PassThru
    $pgProcess.WaitForExit()
    if ($pgProcess.ExitCode -ne 0) { throw 'PostgreSQL startup failed; see work/postgres.log.' }
}
$exists = & "$PostgresBin/psql.exe" -h 127.0.0.1 -p 55432 -U riskguard -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='riskguard'"
if ($LASTEXITCODE -ne 0) { throw 'Cannot connect to local PostgreSQL.' }
if ($exists -ne '1') {
    & "$PostgresBin/createdb.exe" -h 127.0.0.1 -p 55432 -U riskguard riskguard
    if ($LASTEXITCODE -ne 0) { throw 'Database creation failed.' }
}
$env:DATABASE_URL = "postgresql+psycopg://riskguard:$($env:POSTGRES_PASSWORD)@127.0.0.1:55432/riskguard"
if (-not (Select-String -Path '.env' -Pattern '^DATABASE_URL=' -Quiet)) { Add-Content '.env' "DATABASE_URL=$env:DATABASE_URL" }
$python = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Create .venv and install backend/requirements.txt first (see README).' }
Push-Location (Join-Path $projectRoot 'backend')
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
    & $python -m app.seed
    if ($LASTEXITCODE -ne 0) { throw 'Seed failed.' }
    & $python -m app.fx_upgrade
    if ($LASTEXITCODE -ne 0) { throw 'FX strategy upgrade failed.' }
    & $python -m app.bootstrap
    if ($LASTEXITCODE -ne 0) { throw 'Administrator setup failed.' }
    $listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($listening) { throw 'Port 8000 is already in use. Stop the existing API before starting another.' }
    $apiProcess = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'api.stdout.log') -RedirectStandardError (Join-Path $runtime 'api.stderr.log') -PassThru
    $apiProcess.Id | Set-Content (Join-Path $runtime 'api.pid')
    $worker = Start-Process -FilePath $python -ArgumentList @('-m','app.outbox','--watch') -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'outbox.stdout.log') -RedirectStandardError (Join-Path $runtime 'outbox.stderr.log') -PassThru
    $worker.Id | Set-Content (Join-Path $runtime 'outbox.pid')
} finally { Pop-Location }
$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try {
        $response = Invoke-WebRequest 'http://127.0.0.1:8000/health/ready' -UseBasicParsing -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Milliseconds 300 }
}
if (-not $ready) { throw 'API did not become ready; see work/api.stderr.log.' }
Write-Host 'RiskGuard workbench: http://localhost:8000/ (API documentation: /docs; logs in work/).'
