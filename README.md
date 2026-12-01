# SectorWatch Ops — authentication slice

This first slice provides the named operator roster, sign-in, expiring bearer sessions and sign-out. Incident and station workflows are not yet implemented. It is a development demonstration, **not a production authentication system**.

## Development credentials and safety

With `SEED_ON_STARTUP=true`, the three PRD roster accounts are inserted if missing. The default demo password is `watch-demo-only` for `nadia.okafor@sectorwatch.local` (Flight Director), `tomas.novak@sectorwatch.local` (Ground Systems Engineer), and `rohan.mehta@sectorwatch.local` (Watch Officer). Passwords are bcrypt-hashed; rerunning the seed does not overwrite existing users or passwords. The login dropdown fills the default demo password only; if you change `DEMO_PASSWORD`, enter it manually. This seed is opt-in, and `.env` files are ignored. Before deployment disable the seed, change the signing secret, provision accounts securely, use TLS and review session storage, revocation, brute-force protection, operational permissions and credential policies. Sign-out clears the browser session; an issued bearer token remains valid until expiry.

## Run with Compose

Copy `backend/.env.example` to `backend/.env` if not already present. Run `docker compose up --build -d`; open http://localhost:8080. PostgreSQL data resides in the `sectorwatch_data` volume. The backend container applies Alembic migrations before starting and seeds only if configured. The bundled database credentials and compose defaults are local-demo only.

## Run locally

1. Start PostgreSQL: `docker compose up -d db`. The compose database initializes `sectorwatch`. If using an existing server, create the database named by `DB_NAME` separately with an appropriately privileged account; the service does not create databases.
2. In `backend`, copy `.env.example` to `.env`, create a Python 3.12 virtual environment, and run `pip install -r requirements.txt`. Run `alembic upgrade head`, then `uvicorn app.main:app --reload --port 8000`. The API is at `/api/v1`; liveness is `/api/health` and OpenAPI is `/docs`.
3. In `frontend`, copy `.env.example` to `.env`, run `npm install --no-bin-links`, then `npm run dev`. Open http://localhost:5173. Vite proxies `/api` to port 8000. The containerized nginx proxies `/api` to the backend service.

## Verify

Create a **separate disposable** PostgreSQL database `sectorwatch_test` using your database administrator (never point tests at the application database). From `backend`, run `DB_NAME=sectorwatch_test alembic upgrade head`, then `TEST_DB_NAME=sectorwatch_test PYTHONPATH=. python -m pytest -q tests/test_auth.py`. The tests use the configured PostgreSQL server and idempotently seed the test roster. Set `DATABASE_URL` appropriately when using another server. In `frontend`, run `npm test` and `npm run build`. With both tiers running and the default seed enabled, run `node node_modules/@playwright/test/cli.js test --list` followed by `node node_modules/@playwright/test/cli.js test`. Playwright uses the full Chromium channel; install the matching browser with `node node_modules/@playwright/test/cli.js install --no-shell chromium` if unavailable. E2E intentionally uses the live API and database and expects the default demo password.
