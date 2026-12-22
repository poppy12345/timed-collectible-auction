import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 35_000,
  use: {
    baseURL: 'http://127.0.0.1:5174',
    channel: process.env.PLAYWRIGHT_CHANNEL,
    viewport: { width: 1366, height: 880 },
  },
  webServer: [
    {
      command: 'uv run --locked python -m tests.browser_server',
      cwd: '../backend',
      url: 'http://127.0.0.1:8101/api/auctions/auc_001',
      gracefulShutdown: { signal: 'SIGINT', timeout: 5000 },
    },
    {
      command: 'npm run dev -- --port 5174 --strictPort',
      env: { AUCTION_API: 'http://127.0.0.1:8101' },
      url: 'http://127.0.0.1:5174',
    },
  ],
})
