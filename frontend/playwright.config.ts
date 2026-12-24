import path from "node:path";
import { defineConfig } from "@playwright/test";

// Screen tests. Run from frontend/ after `next build`:  npx playwright test
// They start their own backend on port 8000 with a fresh copy of the demo farm
// (backend/e2e.sqlite3) and the built website on port 3100, so stop your own
// backend on port 8000 first, or set E2E_API_PORT=8010 (and E2E_WEB_PORT=3110) to leave yours running: the
// test browser then sends the website's calls for port 8000 to the test backend. Microsoft Edge is used, so no browser download.
const python = process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python";

const apiPort = process.env.E2E_API_PORT ?? "8000";
const webPort = process.env.E2E_WEB_PORT ?? "3100";
const launchOptions = apiPort === "8000" ? {} : { args: [`--host-resolver-rules=MAP localhost:8000 127.0.0.1:${apiPort}`] };

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 }, // passwords are slow to check on purpose, more so on a busy laptop
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${webPort}`, channel: "msedge", trace: "off", screenshot: "only-on-failure", launchOptions },
  webServer: [
    {
      command: `${python} ../backend/manage.py e2e_server --port ${apiPort}`,
      url: `http://127.0.0.1:${apiPort}/api/`,
      env: { SQLITE_PATH: path.resolve(__dirname, "../backend/e2e.sqlite3"), GEMINI_API_KEY: "", PYTHONIOENCODING: "utf-8" },
      timeout: 240_000,
      reuseExistingServer: false,
    },
    {
      command: `node node_modules/next/dist/bin/next start -p ${webPort}`,
      url: `http://localhost:${webPort}/login`,
      env: { NODE_OPTIONS: "--max-old-space-size=1024" },
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
