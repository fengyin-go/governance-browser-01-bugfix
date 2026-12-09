/**
 * 聚焦回归：结果导出页既有的通用 CRUD/筛选/导出/动作流程，
 * 在新增「关系清单工作台」区块后必须保持原样可用。
 * 前置：8000 后端为干净种子状态，5173 dev 在跑。
 */
import { createRequire } from 'node:module'
import { mkdirSync, readFileSync } from 'node:fs'

const require = createRequire('/workspace/frontend/package.json')
const { chromium } = require('playwright-core')

const BASE = process.env.E2E_BASE_URL || 'http://127.0.0.1:5173'
const OUT = '/tmp/rel-acceptance/probe'
mkdirSync(OUT, { recursive: true })
let passed = 0
const check = (c, m) => { if (!c) throw new Error(m); passed++; console.log('  ✓', m) }
function parseCsv(text) {
  const rows = []; let row = [], cell = '', q = false
  const s = text.replace(/^﻿/, '')
  for (let i = 0; i < s.length; i++) {
    const ch = s[i]
    if (q) { if (ch === '"' && s[i + 1] === '"') { cell += '"'; i++ } else if (ch === '"') q = false; else cell += ch }
    else if (ch === '"' && cell === '') q = true
    else if (ch === ',') { row.push(cell); cell = '' }
    else if (ch === '\n') { row.push(cell.replace(/\r$/, '')); if (row.some(v => v)) rows.push(row); row = []; cell = '' }
    else cell += ch
  }
  row.push(cell.replace(/\r$/, '')); if (row.some(v => v)) rows.push(row)
  return rows
}

const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] })
const page = await browser.newPage({ acceptDownloads: true })
const errors = []
page.on('pageerror', e => errors.push(e.message))
try {
  await page.goto(`${BASE}/result_export`, { waitUntil: 'domcontentloaded' })
  const bodyRows = page.locator('tbody tr[data-testid^="row-"]')
  await bodyRows.first().waitFor({ timeout: 15000 })
  check(await bodyRows.count() === 3, '通用导出任务表初始 3 条种子')
  check(await page.getByTestId('rel-workbench').isVisible(), '关系清单工作台区块可见')
  check((await page.getByTestId('rel-workbench').innerText()).includes('暂无关系清单'), '干净后端下工作台显示空态引导')

  const firstValue = await bodyRows.nth(0).locator('td').nth(0).innerText()
  await page.getByTestId('filter-导出名称').fill(firstValue)
  await page.getByTestId('query').click()
  await expectCount(bodyRows, 1)
  check(true, '按导出名称筛选命中 1 条')
  await page.getByTestId('reset').click()
  await expectCount(bodyRows, 3)
  check(true, '重置后恢复 3 条')

  const dlPromise = page.waitForEvent('download', { timeout: 20000 })
  await page.getByTestId('export').click()
  const dl = await dlPromise
  check(dl.suggestedFilename() === 'result_export.csv', `通用导出文件名不变（${dl.suggestedFilename()}）`)
  await dl.saveAs(`${OUT}/result_export.csv`)
  const csv = parseCsv(readFileSync(`${OUT}/result_export.csv`, 'utf8'))
  check(csv[0].slice(0, 3).join(',') === 'id,导出名称,数据范围', '通用 CSV 表头保持 id,导出名称,...')
  check(csv.length >= 4, '通用 CSV 含表头与 3 条记录')

  await page.getByTestId('open-create').click()
  await page.getByTestId('create-modal').waitFor({ state: 'visible' })
  const fields = ["导出名称", "数据范围", "导出格式", "字段筛选", "批次过滤", "分片大小", "创建时间"]
  for (const [i, f] of fields.entries()) await page.getByTestId(`create-${f}`).fill(`探针-result_export-${i + 1}`)
  await page.getByTestId('submit-create').click()
  await page.getByTestId('create-modal').waitFor({ state: 'detached' })
  await expectCount(bodyRows, 4)
  const created = page.locator('tbody tr').filter({ hasText: '探针-result_export-1' }).first()
  await created.waitFor({ state: 'visible' })
  check((await created.getAttribute('data-status')) === '排队中', '新登记任务初始状态排队中')

  const respP = page.waitForResponse(r => r.url().includes('/api/result_export/') && r.url().includes('/actions') && r.request().method() === 'POST', { timeout: 15000 })
  await created.getByRole('button', { name: '发起导出', exact: true }).click()
  const resp = await respP
  check(resp.status() < 400, '发起导出动作 2xx')
  await expectAttr(created, 'data-status', '排队中')
  check(true, '发起导出后状态符合既有流转')

  check(errors.length === 0, `无 pageerror（${errors.join(' | ')}）`)
  console.log(`\ngeneric-result probe 通过：${passed} 项`)
} catch (e) {
  console.error('probe 失败：', e)
  process.exitCode = 1
} finally {
  await browser.close()
}

async function expectCount(locator, n) {
  const start = Date.now()
  while (Date.now() - start < 10000) { if (await locator.count() === n) return; await new Promise(r => setTimeout(r, 150)) }
  throw new Error(`count 期望 ${n} 超时，实际 ${await locator.count()}`)
}
async function expectAttr(locator, attr, value) {
  const start = Date.now()
  while (Date.now() - start < 10000) { if ((await locator.getAttribute(attr)) === value) return; await new Promise(r => setTimeout(r, 150)) }
  throw new Error(`attr ${attr}=${value} 超时，实际 ${await locator.getAttribute(attr)}`)
}
