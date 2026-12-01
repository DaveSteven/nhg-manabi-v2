import { defineConfig, devices } from "@playwright/test";

// Own ports so a running dev server is never reused or disturbed.
// A system HTTP proxy must not swallow requests to the local servers.
process.env.NO_PROXY = [process.env.NO_PROXY, "localhost", "127.0.0.1"].filter(Boolean).join(",");
process.env.no_proxy = process.env.NO_PROXY;

const API_PORT = 8031;
const WEB_PORT = 5199;

export default defineConfig({
  testDir: "./e2e",
  testIgnore: "review/**",
  outputDir: "./e2e/.artifacts/results",
  // One API and one database: keep the run serial and deterministic.
  workers: 1,
  fullyParallel: false,
  reporter: [["list"], ["html", { outputFolder: "e2e/.artifacts/report", open: "never" }]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    locale: "zh-CN",
    timezoneId: "Asia/Tokyo",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium-desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "webkit-desktop", use: { ...devices["Desktop Safari"], viewport: { width: 1440, height: 900 } } },
    { name: "chromium-mobile", use: { ...devices["Pixel 7"] } },
    { name: "webkit-mobile", use: { ...devices["iPhone 13"] } },
  ],
  webServer: [
    {
      command: `../../scripts/e2e_web_api.sh e2e ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `pnpm exec react-router dev --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}/login`,
      env: { BACKEND_URL: `http://127.0.0.1:${API_PORT}`, VITE_DEV_USER_TOKEN: "" },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
