import { defineConfig, devices } from "@playwright/test";

const frontendPort = 3000;
const backendPort = 8000;
const frontendCommand = process.env.PLAYWRIGHT_FRONTEND_COMMAND ?? "npm run dev";
const mockDelayMs = process.env.RECIPE_APPP_MOCK_DELAY_MS ?? "";

export default defineConfig({
  testDir: "./e2e",
  workers: 2,
  timeout: 45_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure"
  },
  webServer: [
    {
      command: `cd .. && PYTHONPATH=src RECIPE_APPP_MOCK_PROVIDER=1 RECIPE_APPP_MOCK_DELAY_MS=${mockDelayMs} uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port ${backendPort}`,
      url: `http://127.0.0.1:${backendPort}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 30_000
    },
    {
      command: frontendCommand,
      url: `http://127.0.0.1:${frontendPort}`,
      reuseExistingServer: !process.env.CI,
      timeout: 30_000
    }
  ],
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
    { name: "firefox", use: { ...devices["Desktop Firefox"], viewport: { width: 1280, height: 800 } } },
    { name: "webkit", use: { ...devices["Desktop Safari"], viewport: { width: 1280, height: 800 } } },
    { name: "mobile", use: { ...devices["iPhone 15"] } },
    { name: "tablet", use: { ...devices["iPad Pro 11"] } }
  ]
});
