import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";

const apiPort = process.env.ELDER_TEST_API_PORT ?? "8765";
const webPort = process.env.ELDER_TEST_WEB_PORT ?? "5178";
const backend = `http://127.0.0.1:${apiPort}`;
const frontend = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 7_000 },
  workers: 1,
  use: {
    actionTimeout: 12_000,
    baseURL: frontend,
    channel: process.env.PLAYWRIGHT_CHROME_CHANNEL ?? "chrome",
    viewport: { width: 390, height: 844 },
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `"${process.env.ELDER_TEST_PYTHON ?? "python"}" -m uvicorn app.main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: "../backend",
      env: {
        DATABASE_URL: `sqlite:///./kan26-e2e-${randomUUID()}.db`,
        JWT_SECRET_KEY: randomUUID() + randomUUID(),
      },
      url: `${backend}/health/db`,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort`,
      env: { ELDER_API_PROXY: backend },
      url: frontend,
    },
  ],
});
