# RiskGuard operations runbook

## Backup and restore validation

Create a PostgreSQL custom-format backup while the service is running:

```powershell
./scripts/backup-native.ps1
```

Backups are written to the ignored `work/backups/` directory. Copy production backups to encrypted storage with retention appropriate to the business.

Verify every release backup by restoring it into an isolated database:

```powershell
./scripts/verify-restore-native.ps1 -BackupPath ./work/backups/riskguard-YYYYMMDD-HHMMSS.dump
```

The verification script refuses to overwrite the primary `riskguard` database. A real recovery should stop API and worker processes, preserve the damaged database, restore into a newly created database, run `alembic upgrade head`, check `/health/ready`, and only then switch the application connection.

## Delivery incidents

Webhook delivery retries use exponential backoff. After `RISKGUARD_WEBHOOK_MAX_ATTEMPTS` failures the message moves to `DEAD`, appears as a critical alert in **效果与交付**, and is no longer retried automatically. Confirm the receiver and signing secret, then use **重试** to move the message back to `PENDING`. Receivers must deduplicate by `X-RiskGuard-Event`.

Each workspace configures its own endpoint and credentials in **接入配置**. API keys and webhook signing secrets are shown only when created or rotated. Store them in the calling system's secret manager before leaving the page. Revoking an API key takes effect immediately. Disabling a configured webhook pauses delivery for that workspace and does not fall back to the legacy environment endpoint.

`RISKGUARD_MASTER_KEY` encrypts webhook signing secrets at rest. Keep the same value across API and worker processes, back it up separately from the database, and restore it together with the database. Losing or changing it makes existing signing secrets unreadable; rotate each affected webhook secret after restoring the correct master key. The `RISKGUARD_API_KEY`, `RISKGUARD_WEBHOOK_URL`, and `RISKGUARD_WEBHOOK_SECRET` environment settings remain migration fallbacks for the default workspace.

## Workspace provisioning

Set a one-time password in the current shell and create the workspace:

```powershell
$env:RISKGUARD_NEW_ORG_ADMIN_PASSWORD='use-a-long-random-password'
cd backend
python -m app.organisations --slug merchant-two --name "Merchant Two" --admin-username merchant-two-admin
```

The command creates an isolated organisation, demo customer, six active starter strategies, and its first administrator. Rule thresholds are starter configuration and require business validation before production use. Staff, customers, events, decisions, cases, FX rates, strategies, labels, audit logs and delivery messages are scoped to the organisation.

## Release order

1. Create and verify a backup.
2. Run `alembic upgrade head`.
3. Start the API and optional outbox worker.
4. Check `/health/ready`, the operations monitoring cards, and one test event.
5. Keep the prior backup until the release has passed the agreed observation period.
