import { defineConfig } from "@playwright/test";

// Locally: PW_CHANNEL=chrome uses the installed Google Chrome (no browser download).
// CI: `npx playwright install --with-deps chromium` first.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  use: {
    baseURL: "http://127.0.0.1:4173",
    channel: process.env.PW_CHANNEL || undefined,
    acceptDownloads: true,
  },
  webServer: {
    command: "npm run build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
