<template>
  <section class="page" data-module="transform_pipeline">
    <header class="page-head">
      <div><h2>转换流水线</h2><p class="page-desc">定义采集后数据的分步转换流水线，支持步骤依赖和失败策略</p></div>
      <div class="page-actions">
        <button class="btn primary" type="button" data-testid="open-create" @click="openCreate">登记转换步骤</button>
        <button
          class="btn primary"
          type="button"
          data-testid="export"
          :disabled="issuing || loadState === 'loading'"
          @click="issueRelationshipListFlow()"
        >{{ issuing ? '正在登记关系清单…' : '导出关系清单' }}</button>
      </div>
    </header>

    <!-- 取图状态条：加载中 / 加载失败（含 503）/ 正常，三态严格区分 -->
    <div
      class="graph-status-bar"
      :class="`is-${loadState}`"
      data-testid="graph-status"
      :data-state="loadState"
      role="status"
      aria-live="polite"
    >
      <template v-if="loadState === 'loading'">
        <span class="graph-status-text">正在加载转换图节点与依赖…</span>
      </template>
      <template v-else-if="loadState === 'error'">
        <span class="graph-status-text error-text" data-testid="graph-load-error">
          转换图加载失败<template v-if="loadError">（{{ loadError }}）</template>：
          本次没有取得图数据，不能显示成 0 个节点；请检查取图接口后重新加载。
        </span>
        <button class="btn" type="button" data-testid="graph-retry" @click="reload">重新加载</button>
      </template>
      <template v-else>
        <span class="graph-status-text ok-text">
          转换图已连接：{{ graph.nodes.length }} 个节点、{{ graph.edges.length }} 条依赖
          <span class="graph-hint">（点击节点可查看步骤详情；导出关系清单按当前全图办理）</span>
        </span>
        <button class="btn ghost" type="button" data-testid="graph-reload" @click="reload">刷新图</button>
      </template>
    </div>

    <!-- 导出办理反馈 -->
    <div
      v-if="issueFeedback"
      class="notice-bar"
      :class="issueFeedback.type === 'ok' ? 'notice-ok' : 'notice-error'"
      data-testid="issue-feedback"
      :data-type="issueFeedback.type"
    >{{ issueFeedback.text }}</div>

    <!-- 中断后待继续的同一笔（刷新页面也能凭幂等键续办） -->
    <div v-if="pendingIntent && !issueFeedback?.text.includes('已写入')" class="notice-bar notice-warn" data-testid="pending-intent">
      <span>有一笔关系清单请求曾中断，将复用同一笔办理（幂等键 {{ pendingIntent.key.slice(0, 8) }}…），重试只登记一次。</span>
      <button class="btn" type="button" data-testid="resume-intent" :disabled="issuing" @click="issueRelationshipListFlow()">
        继续这笔导出
      </button>
    </div>
    <div v-if="issueFeedback?.type === 'error'" class="notice-bar notice-warn" data-testid="issue-interrupted">
      <span>可重试同一笔：服务端按幂等键去重，不会多出清单。</span>
      <button class="btn" type="button" data-testid="retry-issue" :disabled="issuing" @click="issueRelationshipListFlow()">
        {{ issuing ? '重试中…' : '重试同一笔' }}
      </button>
    </div>

    <div class="dag-wrap" ref="dagRef">
      <svg class="dag-svg" :viewBox="`0 0 ${svgW} ${svgH}`" data-testid="dag-svg">
        <defs><marker id="arrowhead" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#94a3b8"/></marker></defs>
        <g v-for="edge in graph.edges" :key="edge.from+'-'+edge.to">
          <line class="dag-edge" :x1="nodePos[edge.from]?.x||0" :y1="nodePos[edge.from]?.y||0" :x2="nodePos[edge.to]?.x||0" :y2="nodePos[edge.to]?.y||0" marker-end="url(#arrowhead)"/>
          <text :x="(nodePos[edge.from]?.x+nodePos[edge.to]?.x)/2" :y="(nodePos[edge.from]?.y+nodePos[edge.to]?.y)/2 - 6" font-size="10" fill="#64748b" text-anchor="middle">{{ edge.label }}</text>
        </g>
        <g v-for="node in graph.nodes" :key="node.id" :class="['dag-node', {selected: selectedNode?.id===node.id}]" :data-node-id="node.id" @click="selectNode(node)" @mousedown="startDrag($event, node)">
          <rect :x="nodePos[node.id]?.x - 60" :y="nodePos[node.id]?.y - 20" width="120" height="40" rx="6" :fill="nodeColor(node.status)"/>
          <text :x="nodePos[node.id]?.x" :y="nodePos[node.id]?.y + 4" text-anchor="middle">{{ node.name || node.label }}</text>
        </g>
      </svg>
      <div v-if="loadState === 'error' && !graph.nodes.length" class="dag-placeholder" data-testid="dag-error-placeholder">
        图数据加载失败，暂无可绘制节点；这与「图中没有节点」是两种状态。
      </div>
    </div>

    <div v-if="selectedNode" class="dag-detail" data-testid="dag-detail">
      <dl><dt>编号</dt><dd>{{ selectedNode.id }}</dd></dl>
      <dl><dt>名称</dt><dd>{{ selectedNode.name || selectedNode.label }}</dd></dl>
      <dl v-for="f in detailFields" :key="f"><dt>{{ f }}</dt><dd>{{ selectedNode[f] ?? '—' }}</dd></dl>
      <div style="grid-column:1/-1; margin-top:8px; display:flex; gap:6px; flex-wrap:wrap;">
        <button v-for="action in actions" :key="action" class="btn" :data-testid="`action-${selectedNode.id}-${action}`" @click="runAction(action, selectedNode)">{{ action }}</button>
      </div>
      <p v-if="actionNotice" class="action-notice" data-testid="action-notice">{{ actionNotice }}</p>
    </div>

    <!-- 关系清单台账：与结果导出工作台同源，编号/状态一致 -->
    <section class="rel-panel" data-testid="rel-panel" aria-label="本次关系清单">
      <header class="rel-panel-head">
        <div>
          <h3>本次关系清单</h3>
          <p class="rel-panel-desc">从转换流水线发起后写入「结果导出」工作台；可按清单编号下载当次办理的 CSV，核对节点与完整依赖。</p>
        </div>
        <div class="rel-panel-actions">
          <button class="btn ghost" type="button" data-testid="rel-refresh" :disabled="listsLoading" @click="loadLists">刷新清单</button>
          <RouterLink class="btn" data-testid="goto-result-export" to="/result_export">到结果导出工作台办理</RouterLink>
        </div>
      </header>
      <p v-if="listsError" class="error-text" data-testid="rel-list-error">{{ listsError }}</p>
      <table class="data-table rel-table">
        <thead>
          <tr><th>清单编号</th><th>状态</th><th>交付范围</th><th>办理时间</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr
            v-for="row in lists"
            :key="row.id"
            :data-testid="`rel-row-${row.id}`"
            :data-code="row['清单编号']"
            :data-status="row.status"
          >
            <td><strong>{{ row['清单编号'] }}</strong></td>
            <td><span class="rel-status" :class="`rel-status-${row.status === '已冻结' ? 'frozen' : 'pending'}`">{{ row.status }}</span></td>
            <td>{{ row['范围说明'] || '—' }}</td>
            <td>{{ row['创建时间'] || '—' }}</td>
            <td class="row-actions">
              <button
                v-if="row.status !== '已冻结'"
                class="link"
                type="button"
                :data-testid="`rel-finalize-${row.id}`"
                :disabled="finalizingId === row.id"
                @click="onFinalize(row)"
              >冻结交付范围</button>
              <button
                class="link"
                type="button"
                :data-testid="`rel-download-${row.id}`"
                :disabled="downloadingId === row.id || row.status !== '已冻结'"
                :title="row.status !== '已冻结' ? '清单尚未冻结交付范围' : `下载 ${row['清单编号']} 的 CSV`"
                @click="onDownload(row)"
              >{{ downloadingId === row.id ? '下载中…' : '下载 CSV' }}</button>
            </td>
          </tr>
          <tr v-if="!lists.length">
            <td colspan="5" class="empty-state">
              {{ listsLoading ? '正在读取关系清单…' : '尚未发起关系清单：点击右上角「导出关系清单」，清单会写入结果导出工作台。' }}
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记转换步骤</h3>
        <label v-for="(field, idx) in columns" :key="field" class="create-field">
          <span>{{ field }}{{ idx < 3 ? ' *' : '（选填）' }}</span>
          <input v-model="createValues[field]" :placeholder="idx < 3 ? `请输入${field}` : `可填步骤 id / 序号 / 名称，多个用逗号分隔`" :required="idx < 3" />
        </label>
        <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">
          <button class="btn" type="button" @click="showCreate=false">取消</button>
          <button class="btn primary" type="submit" data-testid="submit-create" :disabled="creating">{{ creating ? '提交中…' : '提交' }}</button>
        </div>
      </form>
    </div>
    <footer class="page-foot">
      <span data-testid="graph-node-count" :data-state="loadState">{{ footerText }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { request } from '@/api/client'
import {
  downloadRelationshipCsv,
  finalizeRelationshipList,
  issueRelationshipList,
  listRelationshipLists,
  newIdempotencyKey,
  type RelListRecord,
} from '@/api/relationshipLists'

const ENDPOINT = '/api/transform_pipeline'
const INTENT_STORAGE_KEY = 'transform_pipeline_rel_intent_v1'
const columns = ["步骤序号", "步骤名称", "输入字段", "转换逻辑", "输出字段", "依赖步骤", "失败策略"]
const actions = ["测试步骤", "启用步骤", "废弃步骤"]
const STATUS_COLORS: Record<string, string> = {
  '草稿': '#e2e8f0',
  '已测试': '#fef3c7',
  '已生效': '#d1fae5',
  '已废弃': '#fee2e2',
}
const nodeColor = (s: string) => STATUS_COLORS[s] || '#e2e8f0'

type LoadState = 'loading' | 'ready' | 'error'
const loadState = ref<LoadState>('loading')
const loadError = ref('')

const graph = reactive<{ nodes: any[]; edges: any[] }>({ nodes: [], edges: [] })
const nodePos = ref<Record<number, { x: number; y: number }>>({})
const selectedNode = ref<any>(null)
const detailFields = computed(() => columns.filter((f: string) => !['id', 'name', 'label', 'status'].includes(f)))
const svgW = ref(800); const svgH = ref(400)
const errorMessage = ref('')
const actionNotice = ref('')
const creating = ref(false); const showCreate = ref(false)
const createValues = ref<Record<string, string>>({})
let dragNode: any = null; const dagRef = ref<HTMLElement | null>(null)

// ── 关系清单台账与发起状态 ──
const lists = ref<RelListRecord[]>([])
const listsLoading = ref(false)
const listsError = ref('')
const downloadingId = ref<number | null>(null)
const finalizingId = ref<number | null>(null)
const issuing = ref(false)
const issueFeedback = ref<{ type: 'ok' | 'error'; text: string } | null>(null)
const intentKey = ref('')
const pendingIntent = ref<{ key: string; at: number } | null>(readStoredIntent())

function readStoredIntent(): { key: string; at: number } | null {
  try {
    const raw = sessionStorage.getItem(INTENT_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { key?: string; at?: number }
    if (parsed?.key) return { key: String(parsed.key), at: Number(parsed.at) || Date.now() }
  } catch {
    /* 存储不可用时退化为组件内幂等 */
  }
  return null
}
function persistIntent(key: string) {
  const intent = { key, at: Date.now() }
  intentKey.value = key
  pendingIntent.value = intent
  try { sessionStorage.setItem(INTENT_STORAGE_KEY, JSON.stringify(intent)) } catch { /* ignore */ }
}
function clearIntent() {
  intentKey.value = ''
  pendingIntent.value = null
  try { sessionStorage.removeItem(INTENT_STORAGE_KEY) } catch { /* ignore */ }
}

const footerText = computed(() => {
  if (loadState.value === 'loading') return '正在加载节点…'
  if (loadState.value === 'error') {
    return `图加载失败${loadError.value ? `（${loadError.value}）` : ''}：节点数未知，不能按 0 个节点处理`
  }
  return graph.nodes.length === 0
    ? '0 个节点（当前图中确实没有转换步骤）'
    : `${graph.nodes.length} 个节点`
})

function layout(nodes: any[]) {
  const w = 800; const h = Math.max(400, nodes.length * 80)
  svgW.value = w; svgH.value = h
  const pos: Record<number, { x: number; y: number }> = {}
  nodes.forEach((n, i) => { pos[n.id] = { x: 120 + (i % 5) * 150, y: 50 + Math.floor(i / 5) * 80 } })
  nodePos.value = pos
}
function selectNode(node: any) { selectedNode.value = selectedNode.value?.id === node.id ? null : node }
function startDrag(e: MouseEvent, node: any) {
  dragNode = node
  const onMove = (ev: MouseEvent) => { if (!dragNode) return; nodePos.value[node.id] = { x: ev.offsetX, y: ev.offsetY } }
  const onUp = () => { dragNode = null; document.removeEventListener('mousemove', onMove); document.removeEventListener('mouseup', onUp) }
  document.addEventListener('mousemove', onMove); document.addEventListener('mouseup', onUp)
}

async function reload() {
  loadState.value = 'loading'
  errorMessage.value = ''
  try {
    const res = await request(ENDPOINT)
    // 关键修复：503/5xx 必须进入失败态，不能把错误体当成空图显示成 0 个节点。
    if (!res.ok) throw new Error(`取图接口返回 ${res.status}`)
    const data = await res.json()
    graph.nodes = Array.isArray(data.nodes) ? data.nodes : []
    graph.edges = Array.isArray(data.edges) ? data.edges : []
    layout(graph.nodes)
    loadError.value = ''
    loadState.value = 'ready'
    if (selectedNode.value) {
      selectedNode.value = graph.nodes.find((n) => n.id === selectedNode.value.id) ?? null
    }
    void loadLists()
  } catch (e) {
    loadState.value = 'error'
    loadError.value = e instanceof Error ? e.message : '网络异常'
    errorMessage.value = `转换图加载失败：${loadError.value}`
  }
}

async function loadLists() {
  listsLoading.value = true
  listsError.value = ''
  try {
    lists.value = await listRelationshipLists('/api/transform_pipeline')
  } catch (e) {
    listsError.value = e instanceof Error ? e.message : '关系清单读取失败'
  } finally {
    listsLoading.value = false
  }
}

async function issueRelationshipListFlow() {
  issueFeedback.value = null
  actionNotice.value = ''
  if (loadState.value !== 'ready') {
    issueFeedback.value = {
      type: 'error',
      text: `转换图尚未加载成功${loadError.value ? `（${loadError.value}）` : ''}：加载失败不等于没有节点，请先点「重新加载」恢复取图，再用原入口导出关系清单。`,
    }
    return
  }
  // 中断重试复用同一幂等键（含跨刷新从 sessionStorage 恢复的那一笔）。
  const key = pendingIntent.value?.key || intentKey.value || newIdempotencyKey()
  persistIntent(key)
  issuing.value = true
  try {
    const envelope = await issueRelationshipList({
      idempotency_key: key,
      node_ids: graph.nodes.map((n) => Number(n.id)).filter((n) => Number.isFinite(n)),
      policy: 'freeze',
    })
    clearIntent()
    issueFeedback.value = { type: 'ok', text: envelope.message || '关系清单已写入结果导出工作台' }
    await loadLists()
  } catch (e) {
    const msg = e instanceof Error ? e.message : '导出请求未送达'
    issueFeedback.value = {
      type: 'error',
      text: `关系清单请求中断：${msg}。请点「重试同一笔」，同一笔只登记一次。`,
    }
  } finally {
    issuing.value = false
  }
}

async function onDownload(row: RelListRecord) {
  downloadingId.value = row.id
  try {
    const filename = await downloadRelationshipCsv(row['清单编号'] || row.id)
    actionNotice.value = `已开始下载 ${filename}`
  } catch (e) {
    issueFeedback.value = { type: 'error', text: e instanceof Error ? e.message : 'CSV 下载失败' }
  } finally {
    downloadingId.value = null
  }
}

async function onFinalize(row: RelListRecord) {
  finalizingId.value = row.id
  try {
    const envelope = await finalizeRelationshipList(row.id)
    issueFeedback.value = { type: 'ok', text: envelope.message }
    await loadLists()
  } catch (e) {
    issueFeedback.value = { type: 'error', text: e instanceof Error ? e.message : '清单冻结失败' }
  } finally {
    finalizingId.value = null
  }
}

async function runAction(action: string, node: any) {
  actionNotice.value = ''
  try {
    const res = await request(`${ENDPOINT}/${node.id}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    })
    const payload = await res.json().catch(() => null)
    if (!res.ok || !payload?.ok) throw new Error(payload?.message || '操作未生效')
    actionNotice.value = payload.message || '动作已生效'
    await reload()
  } catch (e) {
    actionNotice.value = e instanceof Error ? e.message : '操作失败'
    errorMessage.value = actionNotice.value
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
    const res = await request(ENDPOINT, { method: 'POST', body: JSON.stringify({ values: createValues.value }) })
    const payload = await res.json().catch(() => null)
    if (!res.ok || !payload?.ok) throw new Error(payload?.message || '创建失败')
    showCreate.value = false
    await reload()
  } catch (e: any) {
    errorMessage.value = e instanceof Error ? e.message : '创建失败'
  } finally {
    creating.value = false
  }
}

onMounted(() => {
  void reload()
  void loadLists()
})
</script>

<style scoped>
.graph-status-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin: 10px 0 12px;
  padding: 8px 12px;
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 8px;
  background: #f8fafc;
  font-size: 13px;
}
.graph-status-bar.is-error { border-color: #fecaca; background: #fef2f2; }
.graph-status-bar.is-loading { border-color: #fde68a; background: #fffbeb; }
.graph-status-bar.is-ready { border-color: #bbf7d0; background: #f0fdf4; }
.graph-status-text { line-height: 1.5; }
.graph-hint { color: #64748b; font-size: 12px; }
.ok-text { color: #166534; }
.notice-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin: 8px 0;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.5;
}
.notice-ok { background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; }
.notice-error { background: #fef2f2; border: 1px solid #fecaca; color: #b42318; }
.notice-warn { background: #fffbeb; border: 1px solid #fde68a; color: #92400e; }
.dag-placeholder {
  margin: 8px auto;
  max-width: 520px;
  text-align: center;
  color: #b42318;
  font-size: 13px;
  padding: 12px;
  border: 1px dashed #fca5a5;
  border-radius: 8px;
  background: #fff;
}
.action-notice { margin: 6px 0 0; font-size: 12px; color: #166534; grid-column: 1 / -1; }
.rel-panel {
  margin: 18px 0 12px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 12px;
}
.rel-panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.rel-panel-head h3 { margin: 0 0 4px; font-size: 16px; }
.rel-panel-desc { margin: 0; color: #64748b; font-size: 12px; max-width: 640px; line-height: 1.6; }
.rel-panel-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.rel-table { margin-top: 12px; }
.rel-status { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; }
.rel-status-frozen { background: #d1fae5; color: #065f46; }
.rel-status-pending { background: #fef3c7; color: #92400e; }
.row-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.link { background: none; border: none; color: #2563eb; cursor: pointer; padding: 0; font-size: 13px; }
.link:disabled { color: #94a3b8; cursor: not-allowed; }
</style>
