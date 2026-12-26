import { defineConfig } from "@playwright/test";

// Run: start the API (see README), `npm run build && npm run preview`, then `npm run e2e`.
// Where Playwright cannot download its own browser, point CHROMIUM_PATH (and optionally CHROMIUM_ARGS) at one.
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:4173",
    viewport: { width: 1280, height: 800 },
    launchOptions: {
      executablePath: process.env.CHROMIUM_PATH || undefined,
      args: process.env.CHROMIUM_ARGS ? process.env.CHROMIUM_ARGS.split(" ") : [],
    },
  },
});
