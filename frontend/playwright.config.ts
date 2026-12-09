import { existsSync } from 'node:fs'

import { defineConfig } from '@playwright/test'

// 容器内若装有系统 Chromium（如 /usr/bin/chromium），优先用它，
// 避免未下载/下载不完整的 Playwright 自带浏览器导致无法启动；
// 也可用 PW_CHROMIUM_EXECUTABLE_PATH 显式指定。
// 两者都没有时不传 executablePath，回退到 Playwright 自带浏览器。
const chromiumExecutable =
  process.env.PW_CHROMIUM_EXECUTABLE_PATH
  || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined)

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
      ...(chromiumExecutable ? { executablePath: chromiumExecutable } : {}),
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    },
  },
  reporter: 'line',
})
