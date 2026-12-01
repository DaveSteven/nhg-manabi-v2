import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

/**
 * Screenshots for visual review, on a copy of the local development database
 * (`<DB>_review`), so pages show real content. Not a pass/fail suite.
 * Output: e2e/.artifacts/shots/ (gitignored; may contain exam content).
 */
const API_PORT = 8032;
const WEB_PORT = 5198;
const [api, web] = base.webServer as Exclude<typeof base.webServer, undefined> & object[];

export default defineConfig({
  ...base,
  testDir: "./e2e/review",
  testIgnore: [],
  outputDir: "./e2e/.artifacts/review-results",
  reporter: "list",
  timeout: 300_000,
  use: { ...base.use, baseURL: `http://localhost:${WEB_PORT}` },
  projects: [{ name: "review", use: { browserName: "chromium" } }],
  webServer: [
    {
      ...api!,
      command: `../../scripts/e2e_web_api.sh review ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      timeout: 300_000,
    },
    {
      ...web!,
      command: `pnpm exec react-router dev --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}/login`,
      env: { BACKEND_URL: `http://127.0.0.1:${API_PORT}`, VITE_DEV_USER_TOKEN: "" },
    },
  ],
});
