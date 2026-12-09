/**
 * 关系清单故障修复 —— Chromium 验收脚本（独立于 Playwright testDir，用系统 Chromium）。
 *
 * 用法：
 *   node acceptance.mjs normal503   # 三节点正常导出 + 取图连续两次 503 + 恢复后原入口续办
 *   node acceptance.mjs freeze      # 清单先冻结三步骤；补登记第四步不进本笔，下一笔才含四步
 *   node acceptance.mjs interrupt   # 答复中断 → 另页登记第四步并测试启用、依赖第三步 →
 *                                    # 图恢复后同笔重试 → 原编号下载 4 步完整依赖；重复点选不增清单
 *
 * 前置：后端 127.0.0.1:8000 与前端 E2E_BASE_URL（默认 5173 dev）已启动，且后端为干净种子状态。
 */
import { createRequire } from 'node:module'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire('/workspace/frontend/package.json')
const { chromium } = require('playwright-core')

const SCENARIO = process.argv[2] || 'normal503'
const BASE = process.env.E2E_BASE_URL || 'http://127.0.0.1:5173'
const API = process.env.E2E_API_BASE || 'http://127.0.0.1:8000'
const OUT_DIR = `/tmp/rel-acceptance/downloads/${SCENARIO}`
mkdirSync(OUT_DIR, { recursive: true })

let passed = 0
function check(cond, msg) {
  if (!cond) throw new Error(`断言失败：${msg}`)
  passed += 1
  console.log(`  ✓ ${msg}`)
}
async function waitFor(fn, { timeout = 20000, label = 'condition' } = {}) {
  const start = Date.now()
  let lastErr
  while (Date.now() - start < timeout) {
    try {
      const v = await fn()
      if (v) return v
    } catch (e) { lastErr = e }
    await new Promise((r) => setTimeout(r, 200))
  }
  throw new Error(`等待超时：${label}${lastErr ? `（${lastErr.message}）` : ''}`)
}
async function apiGet(path) {
  const res = await fetch(`${API}${path}`)
  return { status: res.status, json: await res.json().catch(() => null) }
}
async function apiPost(path, body) {
  const res = await fetch(`${API}${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
  })
  return { status: res.status, json: await res.json().catch(() => null) }
}
function parseCsv(text) {
  const records = []
  let row = [], cell = '', quoted = false
  const input = text.replace(/^﻿/, '')
  for (let i = 0; i < input.length; i++) {
    const ch = input[i]
    if (quoted) {
      if (ch === '"' && input[i + 1] === '"') { cell += '"'; i++ }
      else if (ch === '"') quoted = false
      else cell += ch
    } else if (ch === '"' && cell === '') quoted = true
    else if (ch === ',') { row.push(cell); cell = '' }
    else if (ch === '\n') {
      row.push(cell.replace(/\r$/, ''))
      if (row.some((v) => v !== '')) records.push(row)
      row = []; cell = ''
    } else cell += ch
  }
  row.push(cell.replace(/\r$/, ''))
  if (row.some((v) => v !== '')) records.push(row)
  return records
}
function csvSummary(text) {
  const rows = parseCsv(text)
  const header = rows[0]
  const nodes = rows.slice(1).filter((r) => r[0] === 'node').map((r) => ({ id: Number(r[1]), name: r[2], status: r[6] }))
  const edges = rows.slice(1).filter((r) => r[0] === 'edge').map((r) => ({ from: Number(r[3]), to: Number(r[4]), label: r[5] }))
  return { header, nodes, edges }
}
async function downloadByTestId(page, testid, saveName) {
  const promise = page.waitForEvent('download', { timeout: 20000 })
  await page.getByTestId(testid).click()
  const download = await promise
  const path = join(OUT_DIR, saveName)
  await download.saveAs(path)
  return { filename: download.suggestedFilename(), path, text: readFileSync(path, 'utf8') }
}
async function registerStepFour(page, { serial = 'STEP-4', name = '第四个转换步骤', dep = '3' } = {}) {
  await page.goto(`${BASE}/transform_pipeline`)
  await page.locator('g.dag-node').first().waitFor({ timeout: 15000 })
  await page.getByTestId('open-create').click()
  await expectVisible(page.getByTestId('create-modal'))
  const inputs = page.locator('.create-field input')
  await inputs.nth(0).fill(serial)
  await inputs.nth(1).fill(name)
  await inputs.nth(2).fill('user_id,event_time')
  if (dep) await inputs.nth(5).fill(dep) // 依赖步骤
  await page.getByTestId('submit-create').click()
  await page.getByTestId('create-modal').waitFor({ state: 'detached', timeout: 10000 })
  await waitFor(async () => (await page.locator('g.dag-node').count()) === 4, { label: '图出现第 4 个节点' })
  const node4 = page.locator('g.dag-node', { hasText: name }).first()
  await node4.click()
  await page.getByTestId('dag-detail').waitFor({ state: 'visible' })
  await page.getByTestId('action-4-测试步骤').click()
  await waitFor(async () => (await apiGet('/api/transform_pipeline/4')).json?.status === '已测试', { label: '第四步测试通过' })
  await page.getByTestId('action-4-启用步骤').click()
  await waitFor(async () => (await apiGet('/api/transform_pipeline/4')).json?.status === '已生效', { label: '第四步已启用生效' })
  const graph = (await apiGet('/api/transform_pipeline')).json
  check(graph.nodes.length === 4, `补登记后图上有 4 个节点（实际 ${graph.nodes.length}）`)
  check(graph.edges.some((e) => e.from === 3 && e.to === 4), '第四步依赖第三步：边 3→4 存在')
  return graph
}
async function expectVisible(locator) {
  await waitFor(async () => (await locator.isVisible()) ? true : null, { label: '元素可见' })
}

const browser = await chromium.launch({
  executablePath: '/usr/bin/chromium',
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
})
const context = await browser.newContext({ acceptDownloads: true, viewport: { width: 1440, height: 900 } })
const pageErrors = []
const apiErrors = []
context.on('page', (p) => {
  p.on('pageerror', (e) => pageErrors.push(`${p.url()} :: ${e.message}`))
})
const page = await context.newPage()
page.on('pageerror', (e) => pageErrors.push(e.message))
page.on('response', (r) => {
  const u = r.url()
  if (u.includes('/api/') && r.status() >= 400) apiErrors.push(`${r.status()} ${r.request().method()} ${u.replace(BASE, '').replace(API, '')}`)
})

try {
  if (SCENARIO === 'normal503') {
    console.log('\n=== 场景一：三节点正常导出 + 取图连续两次 503 + 恢复续办 ===')
    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page.locator('g.dag-node').first().waitFor({ timeout: 15000 })
    check(await page.locator('g.dag-node').count() === 3, '初始图上有三个节点')
    check((await page.getByTestId('graph-status').getAttribute('data-state')) === 'ready', '取图正常时状态为 ready')
    check((await page.getByTestId('graph-node-count').innerText()).includes('3 个节点'), '页脚显示 3 个节点')

    // 正常导出：发起关系清单
    await page.getByTestId('export').click()
    const relRow = page.locator('[data-testid^="rel-row-"]').first()
    await relRow.waitFor({ state: 'visible', timeout: 15000 })
    const code1 = await relRow.getAttribute('data-code')
    check(code1 === 'REL-0001', `首笔关系清单编号为 REL-0001（实际 ${code1}）`)
    check((await relRow.getAttribute('data-status')) === '已冻结', '清单状态为已冻结')
    const feedback = await page.getByTestId('issue-feedback').innerText()
    check(feedback.includes('REL-0001') && feedback.includes('结果导出'), '发起反馈给出编号并指向结果导出工作台')

    // 从流水线面板按编号下载
    const d1 = await downloadByTestId(page, 'rel-download-1', 'pipeline-REL-0001.csv')
    check(d1.filename.includes('REL-0001') && d1.filename.endsWith('.csv'), `下载文件名带编号：${d1.filename}`)
    let sum1 = csvSummary(d1.text)
    check(JSON.stringify(sum1.header) === JSON.stringify(['type', 'id', 'name', 'from', 'to', 'label', 'status']), 'CSV 表头为 type,id,name,from,to,label,status')
    check(sum1.nodes.length === 3 && sum1.nodes.map((n) => n.id).join(',') === '1,2,3', `CSV 含三个节点（实际 ${sum1.nodes.length}）`)
    check(sum1.edges.length === 2 && sum1.edges.map((e) => `${e.from}->${e.to}`).join(',') === '1->2,2->3', 'CSV 含完整链依赖 1→2、2→3')
    check(sum1.nodes.some((n) => n.name === '转换流水线样例3' && n.status === '已生效'), 'CSV 节点名称/状态可核对')

    // 结果导出工作台同编号同状态，下载内容一致
    await page.goto(`${BASE}/result_export`, { waitUntil: 'domcontentloaded' })
    const wbRow = page.getByTestId('rel-workbench-row-1')
    await wbRow.waitFor({ state: 'visible', timeout: 15000 })
    check((await wbRow.getAttribute('data-code')) === 'REL-0001', '结果导出工作台记录同一编号')
    check((await wbRow.getAttribute('data-status')) === '已冻结', '结果导出状态与流水线一致（已冻结）')
    const scopeText = await wbRow.innerText()
    check(scopeText.includes('3 个转换步骤、2 条依赖关系'), '工作台记录范围与 CSV 内容对得上')
    const d2 = await downloadByTestId(page, 'rel-download-1', 'workbench-REL-0001.csv')
    check(d2.text === d1.text, '两处按同一编号下载的 CSV 内容完全一致')

    // 取图接口连续两次 503
    let failuresLeft = 2
    let graphHits = 0
    await page.route((url) => new URL(url).pathname === '/api/transform_pipeline', async (route) => {
      if (route.request().method() !== 'GET') return route.continue()
      graphHits += 1
      if (failuresLeft > 0) {
        failuresLeft -= 1
        await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Service Unavailable' }) })
      } else {
        await route.continue()
      }
    })

    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page.getByTestId('graph-load-error').waitFor({ state: 'visible', timeout: 15000 })
    let errText = await page.getByTestId('graph-load-error').innerText()
    check(errText.includes('503'), `首次 503 显示加载失败并带状态码：${errText.slice(0, 60)}`)
    check((await page.getByTestId('graph-status').getAttribute('data-state')) === 'error', '首次失败后 graph-status=data-state=error')
    let foot = await page.getByTestId('graph-node-count').innerText()
    check(!/^0\s*个节点/.test(foot.trim()), `失败时页脚不得把 503 说成 0 个节点（实际：${foot.trim()}）`)
    check(foot.includes('加载失败') || foot.includes('未知'), '页脚明确区分加载失败与确实无节点')

    // 第二次取图仍 503（点重新加载）
    await page.getByTestId('graph-retry').click()
    await waitFor(() => graphHits >= 2, { label: '第二次取图请求发出' })
    await page.getByTestId('graph-load-error').waitFor({ state: 'visible', timeout: 15000 })
    errText = await page.getByTestId('graph-load-error').innerText()
    check(errText.includes('503'), '连续第二次 503 仍显示加载失败')
    check((await page.getByTestId('graph-status').getAttribute('data-state')) === 'error', '第二次失败后仍为 error 态')
    foot = await page.getByTestId('graph-node-count').innerText()
    check(!/^0\s*个节点/.test(foot.trim()), '第二次失败仍不显示 0 个节点')

    // 恢复连接后用原入口（同一个「导出关系清单」按钮）继续办理
    await page.getByTestId('graph-retry').click()
    await waitFor(async () => (await page.getByTestId('graph-status').getAttribute('data-state')) === 'ready', { label: '图恢复 ready' })
    check(await page.locator('g.dag-node').count() === 3, '恢复后图上仍是三个节点')
    check((await page.getByTestId('graph-node-count').innerText()).includes('3 个节点'), '恢复后页脚恢复真实节点数')

    await page.getByTestId('export').click()
    await waitFor(async () => (await page.locator('[data-testid^="rel-row-"]').count()) >= 2, { label: '恢复后新清单出现' })
    const code2 = await page.locator('[data-testid^="rel-row-"]').nth(0).getAttribute('data-code')
    check(code2 === 'REL-0002', `恢复后用原入口发起新一笔 REL-0002（实际 ${code2}）`)
    const d3 = await downloadByTestId(page, 'rel-download-2', 'recovery-REL-0002.csv')
    const sum3 = csvSummary(d3.text)
    check(sum3.nodes.length === 3 && sum3.edges.length === 2, '恢复后续办的 CSV 仍是三节点完整依赖')
    check(graphHits >= 3, `故障路由期间取图请求次数符合预期（${graphHits} 次，含两次 503）`)
    const fiveOhThree = apiErrors.filter((e) => e.startsWith('503'))
    check(fiveOhThree.length === 2, `恰好观察到两次 503 响应（实际 ${fiveOhThree.length}）`)
    check(pageErrors.length === 0, `浏览器无 pageerror（${pageErrors.join(' | ')}）`)
    console.log(`\n场景一通过：${passed} 项断言`)
  }

  if (SCENARIO === 'freeze') {
    console.log('\n=== 场景二A：清单冻结交付范围，补登记进入下一次导出 ===')
    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page.locator('g.dag-node').first().waitFor({ timeout: 15000 })
    await page.getByTestId('export').click()
    await page.getByTestId('rel-row-1').waitFor({ state: 'visible', timeout: 15000 })
    check((await page.getByTestId('rel-row-1').getAttribute('data-code')) === 'REL-0001', '先发出三个步骤的 REL-0001')

    // 另一个值班员在另页登记第四步并完成测试、启用、确认依赖第三步
    const page2 = await context.newPage()
    page2.on('pageerror', (e) => pageErrors.push(`page2: ${e.message}`))
    await registerStepFour(page2)
    await page2.close()

    // 原页面刷新图（恢复加载后看到第四步），但 REL-0001 已冻结
    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await waitFor(async () => (await page.locator('g.dag-node').count()) === 4, { label: '原页面图刷新出四节点' })

    await page.goto(`${BASE}/result_export`, { waitUntil: 'domcontentloaded' })
    const wb1 = page.getByTestId('rel-workbench-row-1')
    await wb1.waitFor({ state: 'visible', timeout: 15000 })
    check((await wb1.getAttribute('data-status')) === '已冻结', 'REL-0001 状态保持已冻结')
    check((await wb1.innerText()).includes('3 个转换步骤、2 条依赖关系'), '工作台 REL-0001 范围仍为冻结时的 3 步 2 依赖')
    const frozen = await downloadByTestId(page, 'rel-download-1', 'freeze-REL-0001.csv')
    const sumF = csvSummary(frozen.text)
    check(sumF.nodes.length === 3, `冻结清单 CSV 只含三个步骤（实际 ${sumF.nodes.length}）`)
    check(!frozen.text.includes('第四个转换步骤'), '冻结清单 CSV 不含补登记的第四步')
    check(sumF.edges.map((e) => `${e.from}->${e.to}`).join(',') === '1->2,2->3', '冻结清单只含当时的完整依赖')

    // 下一次导出才采用第四步
    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page.locator('g.dag-node').first().waitFor()
    await page.getByTestId('export').click()
    await waitFor(async () => (await page.locator('[data-testid^="rel-row-"]').count()) >= 2, { label: '第二笔清单出现' })
    await page.goto(`${BASE}/result_export`, { waitUntil: 'domcontentloaded' })
    const wb2 = page.getByTestId('rel-workbench-row-2')
    await wb2.waitFor({ state: 'visible', timeout: 15000 })
    check((await wb2.getAttribute('data-code')) === 'REL-0002', '补登记步骤进入下一次导出 REL-0002')
    check((await wb2.innerText()).includes('4 个转换步骤、3 条依赖关系'), 'REL-0002 范围为 4 步 3 依赖')
    const next = await downloadByTestId(page, 'rel-download-2', 'freeze-REL-0002.csv')
    const sumN = csvSummary(next.text)
    check(sumN.nodes.length === 4 && sumN.nodes.some((n) => n.name === '第四个转换步骤'), '下一笔 CSV 含第四步')
    check(sumN.edges.some((e) => e.from === 3 && e.to === 4), '下一笔 CSV 含 3→4 依赖，且链完整')
    check(['1->2', '2->3', '3->4'].every((k) => sumN.edges.map((e) => `${e.from}->${e.to}`).includes(k)), '下一笔 CSV 完整依赖链 1→2→3→4')

    // 同一幂等键重试只记一次（API 层再验一笔）
    const key = 'freeze-retry-key-001'
    const r1 = await apiPost('/api/transform_pipeline/relationship-lists', { idempotency_key: key })
    const r2 = await apiPost('/api/transform_pipeline/relationship-lists', { idempotency_key: key })
    check(r1.json.entry.id === r2.json.entry.id && r2.json.entry['清单编号'] === r1.json.entry['清单编号'], '同键重试返回同一编号')
    const led = (await apiGet('/api/result_export/relationship-lists')).json
    check(led.total === 3, `台账共 3 笔（UI 两笔 + 幂等一笔；实际 ${led.total}）`)
    check(pageErrors.length === 0, `浏览器无 pageerror（${pageErrors.join(' | ')}）`)
    console.log(`\n场景二A通过：${passed} 项断言`)
  }

  if (SCENARIO === 'interrupt') {
    console.log('\n=== 场景二B：答复中断 + 补登记第四步 + 恢复后同笔续办（原编号 4 步） ===')
    // 仅拦截第一次发起清单的 POST，模拟「答复中断」（请求不到达服务端）
    let abortFirstIssue = true
    await page.route(/\/api\/transform_pipeline\/relationship-lists$/, async (route) => {
      if (route.request().method() === 'POST' && abortFirstIssue) {
        abortFirstIssue = false
        await route.abort('failed')
        return
      }
      await route.continue()
    })

    await page.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page.locator('g.dag-node').first().waitFor({ timeout: 15000 })
    check(await page.locator('g.dag-node').count() === 3, '中断前图上是三个步骤')

    // 发出三个步骤的关系清单，答复中断
    await page.getByTestId('export').click()
    await page.getByTestId('issue-interrupted').waitFor({ state: 'visible', timeout: 15000 })
    await page.getByTestId('retry-issue').waitFor({ state: 'visible' })
    check((await page.getByTestId('issue-feedback').innerText()).includes('中断'), '页面提示请求中断并提供同一笔重试')
    await waitFor(async () => (await apiGet('/api/transform_pipeline/relationship-lists')).json.total === 0, { label: '中断请求未落台账' })
    check(true, '中断的首次请求未在工作台产生清单')

    // 另页登记第四步：测试、启用、确认依赖第三步
    const page2 = await context.newPage()
    page2.on('pageerror', (e) => pageErrors.push(`page2: ${e.message}`))
    await registerStepFour(page2)
    await page2.close()

    // 随后才让原页面图恢复加载（刷新取图，拿到含第四步的完整图）
    await page.getByTestId('graph-reload').click()
    await waitFor(async () => (await page.locator('g.dag-node').count()) === 4, { label: '原页面图恢复加载出四节点' })
    check((await page.getByTestId('graph-status').getAttribute('data-state')) === 'ready', '图恢复连接')

    // 用原入口的「重试同一笔」继续（幂等键不变）
    await page.getByTestId('retry-issue').click()
    const relRow1 = page.getByTestId('rel-row-1')
    await relRow1.waitFor({ state: 'visible', timeout: 20000 })
    check((await relRow1.getAttribute('data-code')) === 'REL-0001', `续办沿用原编号 REL-0001（实际 ${await relRow1.getAttribute('data-code')}）`)
    check((await relRow1.getAttribute('data-status')) === '已冻结', '续办后清单已冻结')
    const ledger = (await apiGet('/api/result_export/relationship-lists')).json
    check(ledger.total === 1 && ledger.items[0]['清单编号'] === 'REL-0001', '中断重试后台账只有一笔，编号未变')
    check(ledger.items[0].node_count === 4 && ledger.items[0].edge_count === 3,
      `恢复后取得交付资格的清单纳入已生效第四步与完整依赖（${ledger.items[0].node_count} 步 / ${ledger.items[0].edge_count} 依赖）`)

    // 重开转换流水线：从原编号下载
    const page3 = await context.newPage()
    page3.on('pageerror', (e) => pageErrors.push(`page3: ${e.message}`))
    await page3.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page3.getByTestId('rel-row-1').waitFor({ state: 'visible', timeout: 15000 })
    check((await page3.getByTestId('rel-row-1').getAttribute('data-code')) === 'REL-0001', '重开转换流水线仍见原编号')
    const reopen1 = await downloadByTestId(page3, 'rel-download-1', 'reopen-pipeline-1.csv')
    const s1 = csvSummary(reopen1.text)
    check(s1.nodes.length === 4, `重开后从原编号下载含 4 个步骤（实际 ${s1.nodes.length}）`)
    check(s1.nodes.map((n) => n.name).includes('第四个转换步骤'), 'CSV 包含补登记并已启用的第四步')
    check(['1->2', '2->3', '3->4'].every((k) => s1.edges.map((e) => `${e.from}->${e.to}`).includes(k)), 'CSV 含完整依赖 1→2→3→4')

    // 再重开一次转换流水线，再次点选同一编号下载：不多清单
    await page3.goto(`${BASE}/transform_pipeline`, { waitUntil: 'domcontentloaded' })
    await page3.getByTestId('rel-row-1').waitFor({ state: 'visible' })
    const reopen2 = await downloadByTestId(page3, 'rel-download-1', 'reopen-pipeline-2.csv')
    check(reopen2.text === reopen1.text, '两次恢复点选同一编号下载内容一致')

    // 重开结果导出，从原编号下载一份
    const page4 = await context.newPage()
    page4.on('pageerror', (e) => pageErrors.push(`page4: ${e.message}`))
    await page4.goto(`${BASE}/result_export`, { waitUntil: 'domcontentloaded' })
    const wb = page4.getByTestId('rel-workbench-row-1')
    await wb.waitFor({ state: 'visible', timeout: 15000 })
    check((await wb.getAttribute('data-code')) === 'REL-0001' && (await wb.getAttribute('data-status')) === '已冻结', '重开结果导出：编号与状态对得上')
    const wbCsv = await downloadByTestId(page4, 'rel-download-1', 'reopen-workbench-1.csv')
    check(wbCsv.text === reopen1.text, '结果导出按原编号下载的 CSV 与流水线侧一致')

    // 重复点选同一编号 / 多次恢复后台账仍只有一笔
    const ledger2 = (await apiGet('/api/result_export/relationship-lists')).json
    check(ledger2.total === 1, `多次恢复点选同一编号后仍只有一笔清单（实际 ${ledger2.total}）`)
    const graph = (await apiGet('/api/transform_pipeline')).json
    check(graph.nodes.length === 4, '图最终为四个节点')
    check(pageErrors.length === 0, `浏览器无 pageerror（${pageErrors.join(' | ')}）`)
    const unexpected = apiErrors.filter((e) => !e.startsWith('503'))
    check(unexpected.length === 0, `无意外 4xx/5xx 响应（${unexpected.join(' | ')}）`)
    console.log(`\n场景二B通过：${passed} 项断言`)
  }

  console.log(`\n全部通过：${SCENARIO}（${passed} 项断言）。CSV 产物目录：${OUT_DIR}`)
} catch (e) {
  console.error(`\n验收场景 ${SCENARIO} 失败：`, e)
  try {
    writeFileSync(join(OUT_DIR, 'ERROR.txt'), `${e.stack || e}\n\npageErrors:\n${pageErrors.join('\n')}\n\napiErrors:\n${apiErrors.join('\n')}`)
  } catch {}
  await browser.close()
  process.exitCode = 1
} finally {
  await browser.close().catch(() => {})
}
