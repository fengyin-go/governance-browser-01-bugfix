import { defineConfig } from '@playwright/test'

// 本机验收用配置：复用系统 Chromium（/usr/bin/chromium），
// 避免依赖 `npx playwright install` 下载的浏览器构建。
// 官方 `npm run test:e2e` 仍使用 playwright.config.ts（默认 Playwright 浏览器）。
export default defineConfig({
  testDir: './tests',
  timeout: 300_000,
  expect: { timeout: 10_000 },
  workers: 1,
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5173',
    browserName: 'chromium',
    headless: true,
    actionTimeout: 10_000,
    launchOptions: {
      executablePath: process.env.PW_CHROMIUM_EXECUTABLE || '/usr/bin/chromium',
      args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
    },
  },
  reporter: [['line']],
})
