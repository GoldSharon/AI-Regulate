import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.js',
  workers: 3,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5184',
    viewport: { width: 1440, height: 900 },
    launchOptions: { executablePath: process.env.CHROME_BIN || undefined },
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'npm run preview -- --port 5184',
    url: 'http://127.0.0.1:5184',
    reuseExistingServer: false,
  },
});
