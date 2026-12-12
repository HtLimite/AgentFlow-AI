import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "./tests/browser",
  use: { baseURL, serviceWorkers: "block" },
  webServer: {
    command: "pnpm dev:web --hostname 127.0.0.1 --port 3100",
    url: `${baseURL}/demo`,
    env: { NEXT_TELEMETRY_DISABLED: "1", NEXT_PUBLIC_API_BASE_URL: "", API_INTERNAL_URL: "" },
  },
});
