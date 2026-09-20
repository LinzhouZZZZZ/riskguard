param([string]$OutputDirectory = '')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
if(-not $OutputDirectory){$OutputDirectory=Join-Path $projectRoot 'work/backups'}
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
foreach($line in Get-Content (Join-Path $projectRoot '.env')){if($line -match '^([A-Z_]+)=(.*)$'){[Environment]::SetEnvironmentVariable($matches[1],$matches[2],'Process')}}
$env:PGPASSWORD=$env:POSTGRES_PASSWORD
$pgDump=Join-Path $projectRoot 'work/pgsql/bin/pg_dump.exe'
if(-not (Test-Path $pgDump)){throw 'PostgreSQL backup program not found.'}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
$target=Join-Path $OutputDirectory "riskguard-$stamp.dump"
& $pgDump -h 127.0.0.1 -p 55432 -U riskguard -d riskguard -Fc -f $target
if($LASTEXITCODE -ne 0){throw 'Backup failed.'}
Write-Host "Backup created: $target"
