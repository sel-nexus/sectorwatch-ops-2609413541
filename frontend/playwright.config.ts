import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 30000,
  // Shared audit history is paginated; avoid other journeys inserting events mid-check.
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:5173', channel: 'chromium', trace: 'retain-on-failure' },
  // Before running: configure backend/.env for a disposable PostgreSQL database
  // and SEED_ON_STARTUP=true; from backend/ run `alembic upgrade head`, then
  // `uvicorn app.main:app --port 8000` in a separate process. Install backend
  // requirements and frontend npm dependencies first. Vite proxies /api there.
  // These journeys mutate data; never point them at production or valuable data.
  webServer: {
    command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: false,
    timeout: 30000,
  },
});
