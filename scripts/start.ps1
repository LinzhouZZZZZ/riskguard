$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath '.env')) {
    $dbSecret = [guid]::NewGuid().ToString('N')
    $apiSecret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    "POSTGRES_PASSWORD=$dbSecret`nRISKGUARD_API_KEY=$apiSecret" | Set-Content -LiteralPath '.env' -Encoding ascii
}
if (-not (Select-String -Path '.env' -Pattern '^RISKGUARD_ADMIN_PASSWORD=' -Quiet)) {
    $adminSecret = [guid]::NewGuid().ToString('N')
    Add-Content '.env' "`nRISKGUARD_ADMIN_USERNAME=admin`nRISKGUARD_ADMIN_PASSWORD=$adminSecret"
}
if (-not (Select-String -Path '.env' -Pattern '^RISKGUARD_MASTER_KEY=' -Quiet)) {
    $masterSecret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    Add-Content '.env' "`nRISKGUARD_MASTER_KEY=$masterSecret"
}
docker compose up -d --build --wait
if ($LASTEXITCODE -ne 0) { throw 'Local deployment failed. Check Docker Desktop and docker compose logs.' }
docker compose exec -T api python -m app.seed
if ($LASTEXITCODE -ne 0) { throw 'Development seed failed.' }
docker compose exec -T api python -m app.fx_upgrade
if ($LASTEXITCODE -ne 0) { throw 'FX strategy upgrade failed.' }
docker compose exec -T api python -m app.bootstrap
if ($LASTEXITCODE -ne 0) { throw 'Administrator setup failed.' }
Write-Host 'RiskGuard workbench: http://localhost:8000/ (API documentation: /docs)'
Write-Host 'API key is in the local .env file; send it as X-API-Key.'
