import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// Starts its own backend on simulated data. PORT and PYTHON can be set when 8000 is taken or python is elsewhere.
const port = process.env.PORT ?? "8000";
const url = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "tests/e2e",
  use: { baseURL: url, colorScheme: "dark" },
  webServer: {
    command: `"${process.env.PYTHON ?? "python"}" -m uvicorn app.main:app --port ${port}`,
    cwd: "../backend",
    url: `${url}/api/health`,
    reuseExistingServer: false,
    env: { DATA_MODE: "seeded", BRIEF_ENABLED: "false", DATA_DIR: join(tmpdir(), `market-intel-e2e-${port}`) },
  },
});
