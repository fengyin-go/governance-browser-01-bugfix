import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

type ModuleCase = {
  key: string
  fields: string[]
  actions: string[]
  actionTargets: string[]
  shape: string
}

const modules: ModuleCase[] = [
  {
    "key": "crawler_config",
    "fields": [
      "任务名称",
      "目标URL",
      "解析模板",
      "采集频率",
      "超时阈值",
      "重试上限",
      "数据源标识"
    ],
    "actions": [
      "提交校验",
      "启用任务",
      "暂停任务",
      "停用任务"
    ],
    "actionTargets": [
      "草稿",
      "已校验",
      "已启用",
      "已暂停"
    ],
    "shape": "crud-table"
  },
  {
    "key": "data_source",
    "fields": [
      "源标识",
      "源名称",
      "接入协议",
      "连接参数",
      "认证方式",
      "数据格式",
      "字符编码"
    ],
    "actions": [
      "验证连接",
      "正式接入",
      "断开连接",
      "标记废弃"
    ],
    "actionTargets": [
      "待验证",
      "验证通过",
      "已接入",
      "已断开"
    ],
    "shape": "crud-table"
  },
  {
    "key": "fetch_schedule",
    "fields": [
      "调度名称",
      "绑定任务",
      "cron表达式",
      "并发数",
      "批次窗口",
      "优先级",
      "生效时段"
    ],
    "actions": [
      "激活计划",
      "暂停计划",
      "归档计划"
    ],
    "actionTargets": [
      "草稿",
      "已激活",
      "已暂停"
    ],
    "shape": "crud-table"
  },
  {
    "key": "rate_guard",
    "fields": [
      "规则名称",
      "绑定任务",
      "每秒上限",
      "突发容量",
      "冷却时长",
      "熔断阈值",
      "降级策略"
    ],
    "actions": [
      "启用规则",
      "手动熔断",
      "关闭规则"
    ],
    "actionTargets": [
      "草稿",
      "已生效",
      "已生效"
    ],
    "shape": "crud-table"
  },
  {
    "key": "field_mapper",
    "fields": [
      "规则名称",
      "源字段路径",
      "目标字段名",
      "数据类型",
      "转换函数",
      "默认值",
      "是否必填"
    ],
    "actions": [
      "提交校验",
      "启用规则",
      "废弃规则"
    ],
    "actionTargets": [
      "草稿",
      "已校验",
      "已生效"
    ],
    "shape": "crud-table"
  },
  {
    "key": "parse_rule",
    "fields": [
      "模板名称",
      "数据格式",
      "解析器类型",
      "提取表达式",
      "嵌套层级",
      "数组展开",
      "多值分隔符"
    ],
    "actions": [
      "测试解析",
      "正式应用",
      "标记过期"
    ],
    "actionTargets": [
      "草稿",
      "已测试",
      "已应用"
    ],
    "shape": "crud-table"
  },
  {
    "key": "quality_audit",
    "fields": [
      "规则名称",
      "绑定任务",
      "校验维度",
      "阈值条件",
      "采样比例",
      "违规动作",
      "告警渠道"
    ],
    "actions": [
      "启用规则",
      "暂停规则",
      "废弃规则"
    ],
    "actionTargets": [
      "草稿",
      "已启用",
      "已暂停"
    ],
    "shape": "crud-table"
  },
  {
    "key": "dedup_engine",
    "fields": [
      "策略名称",
      "唯一键组合",
      "时间窗口",
      "去重粒度",
      "冲突解决",
      "保留策略",
      "索引字段"
    ],
    "actions": [
      "启用策略",
      "暂停策略",
      "废弃策略"
    ],
    "actionTargets": [
      "草稿",
      "已生效",
      "已暂停"
    ],
    "shape": "crud-table"
  },
  {
    "key": "batch_registry",
    "fields": [
      "批次编号",
      "绑定任务",
      "采集时间",
      "记录数",
      "成功数",
      "失败数",
      "校验状态"
    ],
    "actions": [
      "标记完成",
      "发起重采",
      "批量校验"
    ],
    "actionTargets": [
      "进行中",
      "全部失败",
      "已完成"
    ],
    "shape": "crud-table"
  },
  {
    "key": "error_handler",
    "fields": [
      "异常类型",
      "绑定批次",
      "错误码",
      "错误详情",
      "发生时间",
      "重试次数",
      "处置结果"
    ],
    "actions": [
      "发起重试",
      "标记解决",
      "标记忽略"
    ],
    "actionTargets": [
      "未处置",
      "重试中",
      "未处置"
    ],
    "shape": "crud-table"
  },
  {
    "key": "data_retry",
    "fields": [
      "重采编号",
      "关联批次",
      "失败原因",
      "重采策略",
      "保留范围",
      "覆盖模式",
      "重采状态"
    ],
    "actions": [
      "启动重采",
      "放弃重采"
    ],
    "actionTargets": [
      "待执行",
      "执行中"
    ],
    "shape": "crud-table"
  },
  {
    "key": "collection_monitor",
    "fields": [
      "指标名称",
      "绑定任务",
      "采集周期",
      "成功率",
      "平均耗时",
      "数据量",
      "健康评分"
    ],
    "actions": [
      "刷新指标",
      "确认异常"
    ],
    "actionTargets": [
      "正常",
      "异常"
    ],
    "shape": "crud-table"
  },
  {
    "key": "transform_pipeline",
    "fields": [
      "步骤序号",
      "步骤名称",
      "输入字段",
      "转换逻辑",
      "输出字段",
      "依赖步骤",
      "失败策略"
    ],
    "actions": [
      "测试步骤",
      "启用步骤",
      "废弃步骤"
    ],
    "actionTargets": [
      "草稿",
      "已测试",
      "已生效"
    ],
    "shape": "dag-graph"
  },
  {
    "key": "archive_store",
    "fields": [
      "归档编号",
      "数据来源",
      "归档时间",
      "存储路径",
      "压缩算法",
      "保留天数",
      "校验和"
    ],
    "actions": [
      "触发归档",
      "重新校验",
      "标记清理"
    ],
    "actionTargets": [
      "已完成",
      "校验失败",
      "已过期"
    ],
    "shape": "crud-table"
  },
  {
    "key": "field_standard",
    "fields": [
      "标准名称",
      "字段标识",
      "数据类型",
      "格式约束",
      "枚举范围",
      "精度要求",
      "空值策略"
    ],
    "actions": [
      "发布标准",
      "废止标准"
    ],
    "actionTargets": [
      "草稿",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "api_adapter",
    "fields": [
      "配置名称",
      "端点URL",
      "请求方法",
      "认证令牌",
      "分页策略",
      "响应格式",
      "限速配置"
    ],
    "actions": [
      "测试连通",
      "启用配置",
      "停用配置"
    ],
    "actionTargets": [
      "待测试",
      "已连通",
      "已连通"
    ],
    "shape": "crud-table"
  },
  {
    "key": "incremental_tracker",
    "fields": [
      "游标名称",
      "绑定任务",
      "增量字段",
      "上次水位",
      "当前水位",
      "增量方式",
      "偏移量"
    ],
    "actions": [
      "重置游标",
      "确认回退"
    ],
    "actionTargets": [
      "回退",
      "断连"
    ],
    "shape": "crud-table"
  },
  {
    "key": "result_export",
    "fields": [
      "导出名称",
      "数据范围",
      "导出格式",
      "字段筛选",
      "批次过滤",
      "分片大小",
      "创建时间"
    ],
    "actions": [
      "发起导出",
      "取消导出"
    ],
    "actionTargets": [
      "排队中",
      "导出中"
    ],
    "shape": "crud-table"
  },
  {
    "key": "lineage_graph",
    "fields": [
      "关系ID",
      "上游节点",
      "下游节点",
      "数据字段",
      "转换类型",
      "关系强度",
      "更新时间"
    ],
    "actions": [
      "刷新血缘",
      "标记断链"
    ],
    "actionTargets": [
      "正常",
      "待验证"
    ],
    "shape": "dag-graph"
  },
  {
    "key": "template_mgr",
    "fields": [
      "模板名称",
      "模板分类",
      "适用场景",
      "预置规则",
      "参数占位",
      "版本号",
      "发布状态"
    ],
    "actions": [
      "发布模板",
      "撤回模板",
      "归档模板"
    ],
    "actionTargets": [
      "草稿",
      "已发布",
      "已发布"
    ],
    "shape": "crud-table"
  }
]
const crudModules = modules.filter(m => m.shape === 'crud-table')
const dagModules = modules.filter(m => m.shape === 'dag-graph')
const timelineModules = modules.filter(m => m.shape === 'job-timeline')
const analysisModules = modules.filter(m => m.shape === 'analysis-dashboard')

function parseCsv(text: string): string[][] {
  const records: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  const input = text.replace(/^\uFEFF/, '')
  for (let index = 0; index < input.length; index++) {
    const char = input[index]
    if (quoted) {
      if (char === '"' && input[index + 1] === '"') { cell += '"'; index++ }
      else if (char === '"') { quoted = false }
      else { cell += char }
    } else if (char === '"' && cell === '') { quoted = true }
    else if (char === ',') { row.push(cell); cell = '' }
    else if (char === '\n') {
      row.push(cell.replace(/\r$/, ''))
      if (row.some(v => v !== '')) records.push(row)
      row = []; cell = ''
    } else { cell += char }
  }
  row.push(cell.replace(/\r$/, ''))
  if (row.some(v => v !== '')) records.push(row)
  return records
}

test('CRUD模块：筛选、导出、登记、动作、指标全链路', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (crudModules.length === 0) { test.skip(); return }

  for (const mod of crudModules) {
    await page.goto(`/${mod.key}`)
    const bodyRows = page.locator('tbody tr[data-testid^="row-"]')
    await expect(bodyRows).toHaveCount(3)
    const firstValue = await bodyRows.nth(0).locator('td').nth(0).innerText()

    await page.getByTestId(`filter-${mod.fields[0]}`).fill(firstValue)
    await page.getByTestId('query').click()
    await expect(bodyRows).toHaveCount(1)
    await page.getByTestId('reset').click()
    await expect(bodyRows).toHaveCount(3)

    const downloadPromise = page.waitForEvent('download')
    await page.getByTestId('export').click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)

    const createdValues = mod.fields.map((f, i) => `验收-${mod.key}-${i+1}`)
    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.entries()) {
      await page.getByTestId(`create-${field}`).fill(createdValues[i])
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
    await expect(bodyRows).toHaveCount(4)

    const createdRow = page.locator('tbody tr').filter({ hasText: createdValues[0] })
    for (const [i, action] of mod.actions.entries()) {
      // 每个动作都等其 POST 响应落定后再断言，避免上一个动作的重载未完成、
      // 连续点击导致同行动作请求在服务端乱序覆盖（首目标可能等于初始状态）。
      const actionResponse = page.waitForResponse(
        (r) => r.request().method() === 'POST'
          && r.url().includes(`/api/${mod.key}/`)
          && r.url().includes('/actions'),
        { timeout: 20_000 },
      )
      await createdRow.getByRole('button', { name: action, exact: true }).click()
      const response = await actionResponse
      expect(response.status()).toBeLessThan(400)
      await expect(createdRow).toHaveAttribute('data-status', mod.actionTargets[i])
    }
  }

  expect(browserErrors).toEqual([])
})

test('DAG拓扑模块：节点渲染、详情、动作、导出', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (dagModules.length === 0) { test.skip(); return }

  for (const mod of dagModules) {
    await page.goto(`/${mod.key}`)
    await expect(page.locator('svg.dag-svg')).toBeVisible()
    await page.locator('g.dag-node').first().waitFor({ timeout: 10000 })
    const nodes = page.locator('g.dag-node')
    const count = await nodes.count()
    expect(count).toBeGreaterThanOrEqual(3)

    await nodes.first().click()
    await expect(page.getByTestId('dag-detail')).toBeVisible()

    if (mod.key === 'transform_pipeline') {
      // 转换流水线的「导出关系清单」改为发起关系清单并写入结果导出工作台：
      // 页面出现清单编号与状态，结果导出工作台同源可查，按编号下载 CSV。
      await page.getByTestId('export').click()
      const relRow = page.locator('[data-testid^="rel-row-"]').first()
      await expect(relRow).toBeVisible({ timeout: 15000 })
      const code = (await relRow.getAttribute('data-code')) ?? ''
      expect(code).toMatch(/^REL-\d{4}$/)
      await expect(relRow).toHaveAttribute('data-status', '已冻结')

      await page.goto('/result_export')
      const workbenchRow = page.locator(`[data-testid^="rel-workbench-row-"]`).filter({ hasText: code }).first()
      await expect(workbenchRow).toBeVisible({ timeout: 15000 })
      await expect(workbenchRow).toHaveAttribute('data-code', code)
      await expect(workbenchRow).toHaveAttribute('data-status', '已冻结')

      const rowId = (await workbenchRow.getAttribute('data-testid'))?.replace('rel-workbench-row-', '') ?? ''
      const downloadPromise = page.waitForEvent('download')
      await page.getByTestId(`rel-download-${rowId}`).click()
      const download = await downloadPromise
      expect(download.suggestedFilename()).toContain('REL-')
      const csvPath = await download.path()
      expect(csvPath).toBeTruthy()
      const csvText = await readFile(csvPath as string, 'utf8')
      const records = parseCsv(csvText)
      const nodeRows = records.filter(r => r[0] === 'node')
      const edgeRows = records.filter(r => r[0] === 'edge')
      expect(nodeRows.length).toBeGreaterThanOrEqual(3)
      expect(edgeRows.length).toBeGreaterThanOrEqual(2)
      expect(csvText).toContain('转换流水线样例1')
      expect(csvText).toContain('edge,,,1,2,')
      expect(csvText).toContain('edge,,,2,3,')

      await page.goto(`/${mod.key}`)
    } else {
      const downloadPromise = page.waitForEvent('download')
      await page.getByTestId('export').click()
      const download = await downloadPromise
      expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)
    }

    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.slice(0,3).entries()) {
      await page.locator('.create-field input').nth(i).fill(`E2E-${mod.key}-${i}`)
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
  }

  expect(browserErrors).toEqual([])
})

test('时间线模块：甘特条渲染、日期筛选、日志查看、登记', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (timelineModules.length === 0) { test.skip(); return }

  for (const mod of timelineModules) {
    await page.goto(`/${mod.key}`)
    await page.locator('.timeline-bar').first().waitFor({ timeout: 10000 })
    const bars = page.locator('.timeline-bar')
    const count = await bars.count()
    expect(count).toBeGreaterThanOrEqual(3)

    await bars.first().click()
    await expect(page.getByTestId('timeline-log')).toBeVisible()

    const downloadPromise = page.waitForEvent('download')
    await page.getByTestId('export').click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)

    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.slice(0,3).entries()) {
      await page.locator('.create-field input').nth(i).fill(`E2E-${mod.key}-${i}`)
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
  }

  expect(browserErrors).toEqual([])
})

test('分析看板模块：KPI卡片、运行分析、图表渲染', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (analysisModules.length === 0) { test.skip(); return }

  for (const mod of analysisModules) {
    await page.goto(`/${mod.key}`)
    await page.getByTestId('kpi-card').first().waitFor({ timeout: 10000 })
    const kpiCards = page.getByTestId('kpi-card')
    const kpiCount = await kpiCards.count()
    expect(kpiCount).toBeGreaterThanOrEqual(2)
    await expect(kpiCards.first().locator('strong')).toBeVisible()

    await page.getByTestId('run-analysis').click()
    await expect(page.locator('.analysis-bar').first()).toBeVisible({ timeout: 5000 })
    await expect(page.locator('.data-table tbody tr').first()).toBeVisible({ timeout: 5000 })
  }

  expect(browserErrors).toEqual([])
})

test('概览汇总', async ({ page }) => {
  test.setTimeout(300_000)
  const totalNew = modules.length * 3
  await page.goto('/')
  const actual = Number(await page.locator('.stat-value').nth(1).innerText())
  expect(actual).toBeGreaterThanOrEqual(totalNew)
})
