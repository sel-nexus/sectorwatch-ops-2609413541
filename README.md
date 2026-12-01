# SectorWatch Ops

SectorWatch Ops is a development demonstration for ground-station operations. Operators can sign in, search and filter the incident queue, record telemetry snapshots, advance incident lifecycle states, add notes and resolutions, and review the audit trail. Engineers and directors can assign incidents and maintain stations; director-only actions include escalation, confirmed incident deletion or note purge, and station decommissioning. The React frontend uses a FastAPI API and PostgreSQL. This is **not a production authentication or operational system**.

## Development credentials and safety

With `SEED_ON_STARTUP=true`, the named roster, example incidents, notes, audit events and stations are inserted when absent. The default demo password is `watch-demo-only` for `nadia.okafor@sectorwatch.local` (Flight Director), `tomas.novak@sectorwatch.local` (Ground Systems Engineer), and `rohan.mehta@sectorwatch.local` (Watch Officer). Passwords are bcrypt-hashed; rerunning the seed does not overwrite existing users or passwords. The login dropdown fills the default demo password only; if you change `DEMO_PASSWORD`, enter it manually. The example configuration enables demo seeding: use only in an isolated development environment. `.env` files are ignored.

The bearer token is stored in browser `sessionStorage` and is accessible to JavaScript. Sign-out removes it from that browser session; the server does not revoke an already issued token, which remains valid until expiry. Before any deployment, disable demo seeding, replace credentials and signing secret, provision accounts securely, use TLS, and review session storage, revocation, brute-force protection, permissions and credential policies. The API stores free text literally, including markup; consumers must render it as text or apply context-appropriate output encoding, not insert it as HTML.

## Run with Compose

Copy `backend/.env.example` to `backend/.env` if not already present. Run `docker compose up --build -d`; open http://localhost:8080. PostgreSQL data resides in the `sectorwatch_data` volume. The backend container applies Alembic migrations before starting and seeds only if configured. The bundled database credentials and compose defaults are local-demo only.

## Run locally

1. Start PostgreSQL: `docker compose up -d db`. The compose database initializes `sectorwatch`. If using an existing server, create the database named by `DB_NAME` separately with an appropriately privileged account; the service does not create databases.
2. In `backend`, copy `.env.example` to `.env`, create a Python 3.12 virtual environment, and run `pip install -r requirements.txt`. Run `alembic upgrade head`, then `uvicorn app.main:app --reload --port 8000`. The API is at `/api/v1`; liveness is `/api/health` and OpenAPI is `/docs`.
3. In `frontend`, copy `.env.example` to `.env`, run `npm install --no-bin-links`, then `npm run dev`. Open http://localhost:5173. Vite proxies `/api` to port 8000. The containerized nginx proxies `/api` to the backend service.

## Verify

Backend tests use a real PostgreSQL server and modify data. Create a **separate disposable** database, e.g. `sectorwatch_test`, using your database administrator; never use an application database. Its name must end in `_test` and differ from the configured application `DB_NAME`. In `backend`, with dependencies installed and `.env` configured, run:

```sh
# Point DATABASE_URL at your test PostgreSQL server (the path is replaced by DB_NAME).
export DATABASE_URL='postgresql+asyncpg://sectorwatch:sectorwatch@localhost:5432/postgres'
DB_NAME=sectorwatch_test alembic upgrade head
TEST_DB_NAME=sectorwatch_test PYTHONPATH=. python -m pytest -q tests --ignore=tests/test_integration.py
# Required cross-feature integration suite (run after the unit/API suite):
TEST_DB_NAME=sectorwatch_test PYTHONPATH=. python -m pytest -q tests/test_integration.py
```

The API test lifespan seeds examples and tests may leave records in the disposable database; discard it after use. Service tests use rolled-back transactions. In `frontend`, run `npm install --no-bin-links`, `npm test`, and `npm run build`. With both tiers running against a disposable seeded application database, run `node node_modules/@playwright/test/cli.js test --list` and then `node node_modules/@playwright/test/cli.js test`. Playwright uses the full Chromium channel; install it with `node node_modules/@playwright/test/cli.js install --no-shell chromium` if unavailable. E2E uses the live API and database and expects the default demo password; it can mutate data.
