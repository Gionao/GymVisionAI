import { defineConfig } from '@playwright/test';

const port = Number(process.env['GYMVISION_WEB_PORT'] ?? 4271);

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 35_000,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    channel: process.env['GYMVISION_BROWSER_CHANNEL'] || undefined,
    acceptDownloads: true,
    actionTimeout: 7000, trace: 'retain-on-failure',
  },
  webServer: {
    command: `npm run start -- --port ${port}`,
    url: `http://127.0.0.1:${port}`,
    timeout: 120_000,
  },
});
