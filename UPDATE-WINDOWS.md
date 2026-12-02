# Upgrade Madster Charge V3 to V4 on Windows

Open PowerShell in the existing Madster Charge directory, with Docker Desktop running. Use the same directory and Compose project so PostgreSQL and Qdrant keep their existing volumes. Change the ZIP path if necessary.

```powershell
$MadsterZip = Join-Path $env:USERPROFILE 'Downloads\Madster-Charge-v4.zip'
$MadsterRoot = (Get-Location).Path
$MadsterEnv = Join-Path $MadsterRoot '.env'
if (!(Test-Path $MadsterEnv) -or !(Test-Path (Join-Path $MadsterRoot 'docker-compose.yml'))) {
    throw 'Run this from your current Madster Charge directory.'
}
$MadsterHash = (Get-FileHash -LiteralPath $MadsterEnv).Hash
$MadsterBackup = Join-Path (Split-Path $MadsterRoot -Parent) ('Madster-v3-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$MadsterStage = Join-Path ([System.IO.Path]::GetTempPath()) ('Madster-v4-' + [guid]::NewGuid())

robocopy $MadsterRoot $MadsterBackup /E /XF .env /XD .git node_modules .next __pycache__ .venv venv
if ($LASTEXITCODE -ge 8) { throw 'Source backup failed.' }
Expand-Archive -LiteralPath $MadsterZip -DestinationPath $MadsterStage
robocopy (Join-Path $MadsterStage 'Madster-Charge') $MadsterRoot /E /XF .env /XD .git node_modules .next
if ($LASTEXITCODE -ge 8) { throw 'Update copy failed. The source backup is available.' }
if ((Get-FileHash -LiteralPath $MadsterEnv).Hash -ne $MadsterHash) { throw '.env changed unexpectedly.' }

docker compose up -d --build backend frontend
if ($LASTEXITCODE -ne 0) { throw 'Docker update failed. Review docker compose logs backend frontend.' }
docker compose ps
Invoke-RestMethod http://localhost:8000/health
Start-Process http://localhost:3000
```

The update overlays tracked source files and preserves local additions. V4 requires no new database revision and no existing source file needs manual deletion. Keep your local key and `AI_MODE=openai`. The script leaves both database volumes in place. Avoid volume pruning and `docker compose down -v`. For rollback, copy the source backup over the same directory using the same exclusions, then rebuild the backend and frontend.

## Live V4 acceptance

Use [MANUAL-ACCEPTANCE-V4.md](MANUAL-ACCEPTANCE-V4.md) for the timed checks. V4 has not been deployed.
