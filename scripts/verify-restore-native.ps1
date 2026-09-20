param([Parameter(Mandatory=$true)][string]$BackupPath,[string]$TargetDatabase='riskguard_restore_validation')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$resolvedBackup=(Resolve-Path -LiteralPath $BackupPath).Path
if($TargetDatabase -eq 'riskguard'){throw 'This validation script never overwrites the primary riskguard database.'}
if($TargetDatabase -notmatch '^riskguard_[a-z0-9_]+$'){throw 'TargetDatabase must be an isolated riskguard_* validation database.'}
foreach($line in Get-Content (Join-Path $projectRoot '.env')){if($line -match '^([A-Z_]+)=(.*)$'){[Environment]::SetEnvironmentVariable($matches[1],$matches[2],'Process')}}
$env:PGPASSWORD=$env:POSTGRES_PASSWORD
$bin=Join-Path $projectRoot 'work/pgsql/bin'
& (Join-Path $bin 'dropdb.exe') -h 127.0.0.1 -p 55432 -U riskguard --if-exists $TargetDatabase
if($LASTEXITCODE -ne 0){throw 'Could not reset validation database.'}
& (Join-Path $bin 'createdb.exe') -h 127.0.0.1 -p 55432 -U riskguard $TargetDatabase
& (Join-Path $bin 'pg_restore.exe') -h 127.0.0.1 -p 55432 -U riskguard -d $TargetDatabase --clean --if-exists $resolvedBackup
if($LASTEXITCODE -ne 0){throw 'Restore failed.'}
$result=& (Join-Path $bin 'psql.exe') -h 127.0.0.1 -p 55432 -U riskguard -d $TargetDatabase -tAc "SELECT 'schema=' || version_num || ', decisions=' || (SELECT count(*) FROM decisions) || ', events=' || (SELECT count(*) FROM events) FROM alembic_version"
if($LASTEXITCODE -ne 0){throw 'Restore integrity query failed.'}
Write-Host "Restore verified in ${TargetDatabase}: $result"
