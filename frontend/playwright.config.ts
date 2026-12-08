import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against a running stack:
 *   backend  : uvicorn on :8000 with DEMO_LOGIN_ENABLED=true and seeded demo data
 *   frontend : next dev/start on E2E_BASE_URL (default http://localhost:3100)
 * Set PW_CHANNEL=chrome or msedge to use an installed browser instead of downloading one.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3100";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: { baseURL, trace: "retain-on-failure", ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}) },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}) } },
    { name: "mobile", use: { ...devices["Pixel 7"], ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}) } },
  ],
  webServer: process.env.E2E_START_SERVER
    ? { command: "npm run dev -- -p 3100", url: baseURL, reuseExistingServer: true, timeout: 120_000 }
    : undefined,
});
