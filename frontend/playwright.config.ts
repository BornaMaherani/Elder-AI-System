import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { tmpdir } from "node:os";
import { join } from "node:path";

const apiPort = process.env.ELDER_TEST_API_PORT ?? "8765";
const webPort = process.env.ELDER_TEST_WEB_PORT ?? "5178";
const backend = `http://127.0.0.1:${apiPort}`;
const frontend = `http://127.0.0.1:${webPort}`;
const database = join(tmpdir(), `elder-e2e-${randomUUID()}.db`).replaceAll("\\", "/");
const managerCode = process.env.ELDER_TEST_MANAGER_CODE ?? randomUUID() + randomUUID();
const browser = process.env.ELDER_TEST_BROWSER;
const production = process.env.ELDER_TEST_PRODUCTION === "1";

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 7_000 },
  workers: 1,
  use: {
    actionTimeout: 12_000,
    baseURL: frontend,
    browserName: browser === "firefox" || browser === "webkit" ? browser : "chromium",
    channel: browser === "firefox" || browser === "webkit"
      ? undefined
      : process.env.PLAYWRIGHT_CHROME_CHANNEL ?? "chrome",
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
        DATABASE_URL: process.env.ELDER_TEST_DATABASE_URL ?? `sqlite:///${database}`,
        JWT_SECRET_KEY: randomUUID() + randomUUID(),
        MANAGER_REGISTRATION_CODE: managerCode,
      },
      url: `${backend}/health/db`,
    },
    {
      command: production
        ? `npm run preview -- --host 127.0.0.1 --port ${webPort} --strictPort --bypass-lock`
        : `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort --bypass-lock`,
      env: { ELDER_API_PROXY: backend },
      url: frontend,
    },
  ],
});

process.env.ELDER_TEST_MANAGER_CODE = managerCode;
