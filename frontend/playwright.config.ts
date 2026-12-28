import { randomBytes } from "node:crypto";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

/** Runs the real stack: PostgreSQL and Redis must be up; everything else is started here. */
const backend = path.join(__dirname, "../backend");
const outbox = path.join(__dirname, "test-results/outbox");

process.env.E2E_OUTBOX = outbox;
const env = {
  ...(process.env as Record<string, string>),
  DATABASE_URL: process.env.E2E_DATABASE_URL ?? "postgresql+psycopg://aip:aip@localhost:5432/aip_e2e",
  REDIS_URL: process.env.E2E_REDIS_URL ?? "redis://localhost:6379/14",
  JWT_SECRET: randomBytes(32).toString("hex"),
  MASTER_KEYS: `e2e:${randomBytes(32).toString("base64")}`,
  COOKIE_SECURE: "false",
  PUBLIC_URL: "http://localhost:3100",
  EMAIL_BACKEND: "file",
  EMAIL_FILE_PATH: outbox,
  STORAGE_LOCAL_PATH: path.join(__dirname, "test-results/storage"),
  ADMIN_PASSWORD: "e2e administrator passphrase",
};

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: true,
  workers: 3,
  forbidOnly: !!process.env.CI,
  outputDir: "test-results/artifacts",
  reporter: "list",
  use: { ...devices["Desktop Chrome"], baseURL: "http://localhost:3100", trace: "retain-on-failure" },
  webServer: [
    { command: "bash ../frontend/e2e/start-backend.sh", cwd: backend, env, url: "http://localhost:8100/api/health/ready", timeout: 90_000, gracefulShutdown: { signal: "SIGTERM", timeout: 5000 } },
    { command: "npx next start -p 3100", env, url: "http://localhost:3100", timeout: 60_000 },
  ],
});
