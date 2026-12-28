import { defineConfig } from "@playwright/test";

/**
 * Runs against a complete installation started with docker-compose.test.yml.
 * E2E_CHANNEL=chrome uses an installed Chrome instead of Playwright's own browser.
 */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  forbidOnly: Boolean(process.env.CI),
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    channel: process.env.E2E_CHANNEL,
    trace: "retain-on-failure",
  },
});
