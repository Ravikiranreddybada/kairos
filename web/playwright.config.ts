import { defineConfig, devices } from "@playwright/test";

const baseURL = "http://127.0.0.1:5189";
const api = "http://127.0.0.1:8749";
const rateLimit = process.env.KAIROS_UI_TEST_RATE_LIMIT ?? "600";
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "firefox", use: devices["Desktop Firefox"] },
    { name: "webkit", use: devices["Desktop Safari"] },
  ],
  use: { baseURL, trace: "retain-on-failure" },
  webServer: [
    {
      command: ".venv/bin/kairos serve --host 127.0.0.1 --port 8749",
      cwd: "..",
      env: { KAIROS_RATE_LIMIT_PER_MIN: rateLimit, KAIROS_LLM_PROVIDER: "fake" },
      url: `${api}/readyz`,
      timeout: 60_000,
    },
    {
      command: "npm run build && npm run preview -- --host 127.0.0.1 --port 5189 --strictPort",
      env: { KAIROS_API_URL: api, KAIROS_WEB_API_KEY: "dev-read-key" },
      url: baseURL,
      timeout: 60_000,
    },
  ],
});
