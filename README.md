# RiskGuard — SME Risk Control Platform

A full-stack, multi-tenant risk management and decisioning platform designed to help small and medium-sized enterprises evaluate business events, detect potentially risky activity, and investigate flagged cases.

RiskGuard demonstrates the engineering behind an enterprise workflow: configurable decision rules, explainable outcomes, human review, version-controlled strategies, secure integration credentials, and reliable event delivery.

> **Portfolio project:** a runnable engineering prototype using synthetic demonstration data. It is not a live financial service or a production-certified fraud detection system.

## Project at a glance

| Area | Implementation |
| --- | --- |
| Frontend | React, Vite, multilingual operations console (English, Chinese and French) |
| Backend | Python, FastAPI, REST APIs |
| Database | PostgreSQL 17, SQLAlchemy, Alembic migrations |
| Risk engine | Configurable JSON rule DSL, historical features, versioned strategies and explainable decisions |
| Security | Organisation-level isolation, employee sessions, role-based access, API key hashing and encrypted webhook configuration |
| Delivery | Transactional outbox, signed webhooks, retries, dead-letter handling |
| Engineering | Automated tests, reproducible business scenarios, GitHub Actions, Docker and Windows deployment scripts |

## Why this project exists

An SME receiving business events such as payments needs more than a binary risk score. Operations teams need to understand *why* a decision was made, investigate exceptions, tune rules safely, and deliver consistent decisions to downstream systems. RiskGuard models these workflows in a single platform while keeping the reasoning and audit trail available for review.

## Key capabilities

- **Risk operations console:** overview metrics, searchable events, evidence, feature snapshots, case queues, fraud labels, audit logs and integration settings.
- **Risk decisioning:** six supported business event types; configurable scoring rules and rule combinations; immutable rule and strategy versions.
- **Human review:** claim, assign, investigate, comment on, escalate and resolve cases. Revision numbers protect against concurrent overwrites.
- **Strategy governance:** historical backtesting, approval thresholds, separation of duties, two-person approval, activation and rollback. Backtesting uses the original feature snapshots and does not change historical decisions.
- **Multi-tenancy:** organisation-scoped data, explicit tenant boundaries and PostgreSQL row-level security. Organisations can reuse external customer and event identifiers independently.
- **Access control:** administrator, risk manager and investigator roles; revocable employee sessions with HttpOnly and SameSite cookies; separate organisation-level ingestion credentials.
- **Reliable integrations:** an outbox entry is written in the same transaction as a decision. An independent worker sends HMAC-SHA256-signed JSON webhooks with exponential retry, dead-letter handling and event identifiers for downstream idempotency.
- **Monitoring and reporting:** PostgreSQL-backed operating metrics, UTC daily trends, paginated data, and confirmed-label-based performance metrics.
- **Internationalisation:** English, Chinese and French with locale-aware formatting and a translation consistency check.

## Architecture

```mermaid
flowchart LR
    A[Client business systems] --> B[FastAPI ingestion API]
    B --> C[Feature calculation and risk engine]
    C --> D[(PostgreSQL)]
    D --> E[Transactional outbox worker]
    E --> F[Signed webhook delivery]
    G[React operations console] <--> H[Authenticated operations API]
    H <--> D
```

See [Architecture and database design](docs/architecture.md) for the ERD, sequence flows and design trade-offs.

## Business workflow

1. Register a customer and submit an event through the authenticated ingestion API.
2. Calculate historical features, normalise foreign currency where applicable, and evaluate the active strategy.
3. Store the decision, feature snapshot, rule evidence and outbox message atomically.
4. Create a review case when the decision requires human investigation.
5. Deliver the decision to a configured downstream endpoint, retaining delivery status and retry history.
6. Record confirmed outcomes; use historical decisions to evaluate proposed strategy changes before approval and release.

Event submission is idempotent: repeating an identical external event returns the original decision; reusing the identifier with different content returns HTTP 409.

## Run locally

### Option A — Docker on Windows

Requirements: Git, PowerShell and a running Docker Desktop installation.

```powershell
git clone https://github.com/LinzhouZZZZZ/riskguard.git
cd riskguard
./scripts/start.ps1
```

The startup script generates local environment credentials on first use, starts PostgreSQL 17, runs Alembic migrations and seeds the six demo strategies and a demonstration customer. Repeated runs do not clear existing data.

| Local endpoint | Purpose |
| --- | --- |
| http://localhost:8000/ | Risk operations console |
| http://localhost:8000/docs | Interactive API documentation |
| http://localhost:8000/health/live | Liveness check |
| http://localhost:8000/health/ready | Database readiness check |

The administrator is created from local environment settings during initial setup; this does not reset an existing account. The API listens on localhost and the Compose database port is not published to the host. Keep generated credentials private and change example settings before deployment.

```powershell
docker compose logs -f api
docker compose exec api python -m pytest -q
Get-Content scripts/smoke.py -Raw | docker compose exec -T api python -
docker compose stop
```

### Option B — Native Windows / VS Code

```powershell
./scripts/start-native.ps1
# To stop:
./scripts/stop-native.ps1
```

The native startup script supports a Python virtual environment and a separate local PostgreSQL 17 installation (loopback port 55432). The repository also includes VS Code tasks and **Open RiskGuard.cmd** for opening the workbench. Local database files, logs and credentials are excluded from version control. Stop the native service before switching to Docker to avoid a port conflict.

The local database and application must be restarted as needed after rebooting. Refer to the [operations guide](docs/operations.md) for backup, restore and release procedures.

### Frontend development

```powershell
cd frontend
npm ci
npm run build
npm run check:i18n
```

Use `npm run dev` for Vite development (the API proxy routes `/api` to the local backend). FastAPI serves the built frontend from `backend/static/`.

## API examples

Register a customer using `POST /api/customers`, then submit an event through the authenticated API. The seeded demonstration environment includes `demo-customer`.

```json
{
  "event_id": "payment-001",
  "event_type": "PAYMENT_CREATED",
  "customer_id": "demo-customer",
  "timestamp": "2026-09-19T08:00:00Z",
  "device_id": "new-device-1"
}
```

Replace the timestamp with the current UTC time when testing. See the Swagger documentation for the exact event schema.

A rule can combine features such as a new device and a high transaction amount:

```json
{
  "key": "NEW_DEVICE_HIGH_VALUE",
  "version": 2,
  "event_type": "PAYMENT_CREATED",
  "kind": "SCORE",
  "weight": 20,
  "condition": {
    "all": [
      {"feature": "is_new_device", "op": "==", "value": true},
      {"feature": "transaction_amount_base", "op": ">", "value": 1000}
    ]
  }
}
```

The base currency defaults to AUD. The feature snapshot retains the original amount, conversion status, exchange-rate version and source. Missing or outdated exchange rates route events for review. Historical rates are versioned rather than overwritten.

### Selected API operations

| Workflow | Endpoint |
| --- | --- |
| Create immutable rule version | `POST /api/rules` |
| Create draft strategy | `POST /api/strategies` |
| Request approval / approve / activate | `POST /api/strategies/{id}/request-approval`, `/approve`, `/activate` |
| Manage lists | `POST /api/lists/entries` |
| Inspect event evidence | `GET /api/events/{external_id}` |
| Investigate / resolve case | `GET /api/cases/{id}`, `POST /api/cases/{id}/resolve` |
| Add exchange rate | `POST /api/fx-rates` |
| Record outcome / view metrics | `POST /api/events/{event_id}/label`, `GET /api/labels/metrics` |
| Monitor / dispatch deliveries | `GET /api/outbox`, `POST /api/outbox/dispatch` |
| Manage integration settings | `GET /api/integrations` |

## Quality assurance

The repository contains engine, API, workflow and PostgreSQL concurrency tests, along with a repeatable core business-case pack.

Previously recorded verification (20 September 2026):

| Check | Recorded result |
| --- | --- |
| PostgreSQL test suite | 53 passed |
| SQLite quick test suite | 51 passed, 2 PostgreSQL-specific tests skipped |
| Core business scenarios | 50 of 50 passed; 75 event checks |
| Database migration | Alembic revision `0008`; model-difference check passed |
| Frontend | Build passed |
| Translation checks | 488 translation entries and 417 UI references passed |

These are documented historical results rather than a claim of fresh test execution at the time of reading.

### Run the tests

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
cd backend
../.venv/Scripts/python -m pytest -q
```

Without `TEST_DATABASE_URL`, tests use a temporary SQLite database and skip PostgreSQL-specific concurrency tests. Set it to a **disposable test database only** for the complete suite; tests rebuild tables. Continuous integration uses PostgreSQL and checks migrations. The application itself uses PostgreSQL and does not silently create tables or initialise production strategies at startup.

## Repository structure

```text
backend/
  app/                 FastAPI routes, validation, models, orchestration,
                       risk engine, features, security and delivery
  migrations/          Versioned PostgreSQL migrations
  tests/               Automated API, engine and business workflow tests
  static/              Built frontend assets
frontend/              React interface, translations and Vite build
database/schema.sql     Database schema
evaluation/            Reproducible core business scenarios
docs/                  Architecture, evaluation and operations guides
scripts/               Startup, smoke test, backup and restore scripts
.github/workflows/      Continuous integration
```

- [Architecture](docs/architecture.md)
- [Evaluation and metric definitions](docs/evaluation.md)
- [Operations and recovery](docs/operations.md)

Some detailed engineering documents currently retain their original Chinese text.

## Engineering decisions and limitations

- Strategy versions and feature snapshots keep decisions reproducible and prevent historical evidence from being silently changed.
- Organisation-level filtering and row-level security provide layered tenant boundaries.
- Confirmed labels, rather than unverified risk flags, are used to calculate outcome-based metrics.
- Demo events are generated using the implemented engine and labelled as demonstration data. Test events submitted through the interface write to the database and can create review cases.
- Transactional locking prioritises consistent cross-customer device/IP and frequency calculations; no production throughput or SLA is claimed.
- The current implementation does not include Redis, allowlisting, live commercial FX feeds or downstream action execution receipts. A `REQUIRE_MFA` decision does not imply that MFA was actually completed.
- Future improvements include organisation-partitioned processing, incremental features, automated FX ingestion and fuller observability.

## Portfolio

Maintained by **Albert Zhao** ([LinzhouZZZZZ](https://github.com/LinzhouZZZZZ)).
