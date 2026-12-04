import { existsSync } from 'node:fs'
import { defineConfig, devices } from '@playwright/test'

const python =
  process.env.E2E_PYTHON ??
  ['.venv/Scripts/python.exe', '.venv/bin/python'].find((path) => existsSync(`../backend/${path}`)) ??
  'python'

/** The store and the API run on their own ports, with a temporary database: see backend/e2e/server.py. */
export default defineConfig({
  testDir: 'tests/e2e',
  // One database is shared by all tests.
  workers: 1,
  forbidOnly: true,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: { baseURL: 'http://localhost:5174', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [
    { name: 'desktop', use: devices['Desktop Chrome'], testIgnore: /mobile/ },
    {
      name: 'phone',
      use: { ...devices['Desktop Chrome'], viewport: { width: 360, height: 740 }, hasTouch: true },
      testMatch: /mobile|checkout/,
    },
  ],
  webServer: [
    {
      command: `"${python}" e2e/server.py`,
      cwd: '../backend',
      url: 'http://localhost:8001/api/health/',
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: 'npx vite --port 5174 --strictPort',
      url: 'http://localhost:5174',
      env: { VITE_API_BASE_URL: 'http://localhost:8001/api', VITE_STRIPE_PUBLISHABLE_KEY: 'pk_test_e2e' },
      reuseExistingServer: false,
    },
  ],
})
