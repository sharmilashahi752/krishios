import path from "node:path";
import { defineConfig } from "@playwright/test";

// Screen tests. Run from frontend/ after `next build`:  npx playwright test
// They start their own backend on port 8000 with a fresh copy of the demo farm
// (backend/e2e.sqlite3) and the built website on port 3100, so stop your own
// backend on port 8000 first. Microsoft Edge is used, so no browser download.
const python = process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: "http://localhost:3100", channel: "msedge", trace: "off", screenshot: "only-on-failure" },
  webServer: [
    {
      command: `${python} ../backend/manage.py e2e_server --port 8000`,
      url: "http://127.0.0.1:8000/api/",
      env: { SQLITE_PATH: path.resolve(__dirname, "../backend/e2e.sqlite3"), GEMINI_API_KEY: "", PYTHONIOENCODING: "utf-8" },
      timeout: 240_000,
      reuseExistingServer: false,
    },
    {
      command: "node node_modules/next/dist/bin/next start -p 3100",
      url: "http://localhost:3100/login",
      env: { NODE_OPTIONS: "--max-old-space-size=1024" },
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
