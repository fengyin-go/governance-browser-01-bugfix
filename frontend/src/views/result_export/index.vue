<template>
  <section class="page" data-module="result_export">
    <header class="page-head">
      <div>
        <h2>结果导出管理</h2>
        <p class="page-desc">管理采集结果的离线导出，支持字段筛选、批次过滤和分片导出</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">登记导出任务</button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">导出结果导出清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 转换流水线关系清单工作台：按清单编号下载当次办理的 CSV -->
    <section class="rel-workbench" data-testid="rel-workbench" aria-label="转换流水线关系清单">
      <header class="rel-workbench-head">
        <div>
          <h3>转换流水线关系清单</h3>
          <p class="rel-workbench-desc">
            由「转换流水线 · 导出关系清单」发起并写入本工作台，编号与状态和转换流水线页一致；
            按清单编号下载当次冻结范围的 CSV，核对采用的节点及节点间完整依赖。
          </p>
        </div>
        <div class="rel-workbench-actions">
          <button class="btn ghost" data-testid="rel-refresh" type="button" :disabled="relLoading" @click="loadRelLists">
            {{ relLoading ? '刷新中…' : '刷新清单' }}
          </button>
          <RouterLink class="btn" data-testid="goto-transform-pipeline" to="/transform_pipeline">返回转换流水线</RouterLink>
        </div>
      </header>
      <p v-if="relError" class="error-text" data-testid="rel-error">{{ relError }}</p>
      <table class="data-table rel-workbench-table">
        <thead>
          <tr>
            <th>关系清单编号</th>
            <th>来源</th>
            <th>状态</th>
            <th>交付范围</th>
            <th>办理时间</th>
            <th>下载次数</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="rel in relLists"
            :key="`rel-${rel.id}`"
            :data-testid="`rel-workbench-row-${rel.id}`"
            :data-code="rel['清单编号']"
            :data-status="rel.status"
          >
            <td><strong data-testid="rel-code">{{ rel['清单编号'] }}</strong></td>
            <td>{{ rel['来源'] || rel['来源模块'] || '转换流水线' }}</td>
            <td>
              <span class="rel-status" :class="rel.status === '已冻结' ? 'rel-status-frozen' : 'rel-status-pending'" data-testid="rel-status">
                {{ rel.status }}
              </span>
            </td>
            <td>{{ rel['范围说明'] || rel['数据范围'] || '—' }}</td>
            <td>{{ rel['创建时间'] || '—' }}</td>
            <td>{{ rel.download_count ?? 0 }}</td>
            <td class="row-actions">
              <button
                v-if="rel.status !== '已冻结'"
                class="link"
                type="button"
                :data-testid="`rel-finalize-${rel.id}`"
                :disabled="relFinalizingId === rel.id"
                @click="finalizeRel(rel)"
              >冻结交付范围</button>
              <button
                class="link primary-link"
                type="button"
                :data-testid="`rel-download-${rel.id}`"
                :disabled="relDownloadingId === rel.id || rel.status !== '已冻结'"
                :title="rel.status !== '已冻结' ? '清单尚未冻结交付范围' : `按 ${rel['清单编号']} 下载当次 CSV`"
                @click="downloadRel(rel)"
              >{{ relDownloadingId === rel.id ? '下载中…' : '下载当次 CSV' }}</button>
            </td>
          </tr>
          <tr v-if="!relLists.length">
            <td colspan="7" class="empty-state">
              {{ relLoading ? '正在读取关系清单…' : '暂无关系清单：请到「转换流水线」页面点击「导出关系清单」发起。' }}
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="relDownloadNotice" class="rel-download-notice" data-testid="rel-download-notice">{{ relDownloadNotice }}</p>
    </section>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in columns" :key="column">{{ column }}</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in columns" :key="column">{{ row[column] ?? '—' }}</td>
          <td class="row-actions">
            <button
              v-for="action in actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="columns.length + 1" class="empty-state">暂无结果导出数据，可先登记导出任务</td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记导出任务</h3>
        <label v-for="field in columns" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条结果导出记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { request } from '@/api/client'
import {
  downloadRelationshipCsv,
  finalizeRelationshipList,
  listRelationshipLists,
  type RelListRecord,
} from '@/api/relationshipLists'

type Row = Record<string, string | number | null>

const ENDPOINT = '/api/result_export'
const columns = ["导出名称", "数据范围", "导出格式", "字段筛选", "批次过滤", "分片大小", "创建时间"]
const actions = ["发起导出", "取消导出"]
const statuses = ["排队中", "导出中", "已完成", "导出失败"]
const metricNames = ["导出总数", "完成数", "失败数"]

const rows = ref<Row[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = columns.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: metricNames[0], value: total.value },
  { label: metricNames[1], value: rows.value.filter((row) => row.status === statuses[1]).length },
  { label: metricNames[2], value: rows.value.filter((row) => row.status === statuses[statuses.length - 1]).length },
])

// ── 转换流水线关系清单工作台（与转换流水线页同一台账） ──
const relLists = ref<RelListRecord[]>([])
const relLoading = ref(false)
const relError = ref('')
const relDownloadingId = ref<number | null>(null)
const relFinalizingId = ref<number | null>(null)
const relDownloadNotice = ref('')

async function loadRelLists() {
  relLoading.value = true
  relError.value = ''
  try {
    relLists.value = await listRelationshipLists('/api/result_export')
  } catch (error) {
    relError.value = error instanceof Error ? error.message : '关系清单读取失败'
  } finally {
    relLoading.value = false
  }
}

async function downloadRel(rel: RelListRecord) {
  relDownloadNotice.value = ''
  relDownloadingId.value = rel.id
  try {
    const filename = await downloadRelationshipCsv(rel['清单编号'] || rel.id)
    relDownloadNotice.value = `已按 ${rel['清单编号']} 下载 ${filename}（范围：${rel['范围说明'] || '台账快照'}）`
    await loadRelLists()
  } catch (error) {
    relError.value = error instanceof Error ? error.message : '关系清单 CSV 下载失败'
  } finally {
    relDownloadingId.value = null
  }
}

async function finalizeRel(rel: RelListRecord) {
  relFinalizingId.value = rel.id
  relError.value = ''
  try {
    const envelope = await finalizeRelationshipList(rel.id)
    relDownloadNotice.value = envelope.message
    await loadRelLists()
  } catch (error) {
    relError.value = error instanceof Error ? error.message : '清单冻结失败'
  } finally {
    relFinalizingId.value = null
  }
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  const query = new URLSearchParams(filters.value).toString()
  try {
    const response = await request(`${ENDPOINT}/export?${query}`)
    if (!response.ok) throw new Error('导出失败，请稍后重试')
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = 'result_export.csv'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(columns.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const response = await request(ENDPOINT, {
      method: 'POST', body: JSON.stringify(createValues.value),
    })
    const payload = await response.json()
    if (!response.ok || !payload.ok) throw new Error(payload.message || '登记失败')
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: Row) {
  errorMessage.value = ''
  try {
    const response = await request(`${ENDPOINT}/${row.id}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    })
    if (!response.ok) {
      throw new Error('结果导出动作未生效，请稍后重试')
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '结果导出操作失败'
  }
}

async function reload() {
  errorMessage.value = ''
  const query = new URLSearchParams(filters.value as Record<string, string>).toString()
  try {
    const response = await request(`${ENDPOINT}?${query}`)
    if (!response.ok) {
      throw new Error('导出任务列表读取失败')
    }
    const payload = await response.json()
    rows.value = payload.items ?? []
    total.value = payload.total ?? rows.value.length
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '结果导出列表读取失败'
  }
}

onMounted(() => {
  void reload()
  void loadRelLists()
})
</script>

<style scoped>
.rel-workbench {
  margin: 14px 0 18px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 12px;
}
.rel-workbench-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.rel-workbench-head h3 { margin: 0 0 4px; font-size: 16px; }
.rel-workbench-desc { margin: 0; color: #64748b; font-size: 12px; line-height: 1.6; max-width: 720px; }
.rel-workbench-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.rel-workbench-table { margin-top: 12px; }
.rel-status { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; white-space: nowrap; }
.rel-status-frozen { background: #d1fae5; color: #065f46; }
.rel-status-pending { background: #fef3c7; color: #92400e; }
.row-actions { display: flex; gap: 10px; flex-wrap: wrap; }
.link { background: none; border: none; color: #2563eb; cursor: pointer; padding: 0; font-size: 13px; }
.link.primary-link { font-weight: 600; }
.link:disabled { color: #94a3b8; cursor: not-allowed; }
.rel-download-notice { margin: 8px 0 0; font-size: 12px; color: #166534; }
</style>
