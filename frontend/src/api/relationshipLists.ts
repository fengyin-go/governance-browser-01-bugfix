/**
 * 转换流水线「关系清单」跨模块办理的统一前端契约。
 *
 * 发起走转换流水线接口（带幂等键，中断重试同一笔只登记一次）；
 * 台账读取与 CSV 下载走结果导出工作台接口（按清单编号 REL-0001）。
 * 两个页面共用这里的类型与下载逻辑，保证编号、状态、文件名口径一致。
 */
import { request } from './client'

export type RelListStatus = '受理中' | '已冻结' | string

export interface RelListRecord {
  id: number
  清单编号: string
  导出名称?: string
  来源模块?: string
  来源?: string
  导出格式?: string
  数据范围?: string
  状态: RelListStatus
  status?: string
  scope_policy?: string
  scope_frozen?: boolean
  node_ids?: number[]
  node_count?: number
  edge_count?: number
  范围说明?: string
  idempotency_key?: string
  note?: string
  operator?: string
  created_at?: string
  创建时间?: string
  frozen_at?: string | null
  冻结时间?: string | null
  download_count?: number
  last_download_at?: string | null
  [key: string]: unknown
}

export interface IssueRelListBody {
  idempotency_key: string
  node_ids?: number[]
  policy?: 'freeze' | 'pending'
  note?: string
}

export interface ActionResultEnvelope<T> {
  ok: boolean
  message: string
  entry?: T
}

async function readEnvelope<T>(response: Response): Promise<T> {
  const payload = (await response.json().catch(() => null)) as
    | (ActionResultEnvelope<T> & Record<string, unknown>)
    | null
  if (!response.ok || !payload || payload.ok === false) {
    const detail =
      payload && typeof payload.message === 'string'
        ? payload.message
        : `请求失败（HTTP ${response.status}）`
    throw new Error(detail)
  }
  return payload as T
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `rel-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`
}

/** 读取关系清单台账；basePath 决定从转换流水线还是结果导出视角读取（同一台账）。 */
export async function listRelationshipLists(
  basePath: '/api/transform_pipeline' | '/api/result_export' = '/api/result_export',
): Promise<RelListRecord[]> {
  const response = await request(`${basePath}/relationship-lists`)
  if (!response.ok) {
    throw new Error(`关系清单台账读取失败（HTTP ${response.status}）`)
  }
  const payload = (await response.json()) as { items?: RelListRecord[] } | RelListRecord[]
  return Array.isArray(payload) ? payload : payload.items ?? []
}

/** 发起一笔关系清单；中断后用同一个 idempotency_key 重试不会重复登记。 */
export async function issueRelationshipList(
  body: IssueRelListBody,
): Promise<ActionResultEnvelope<RelListRecord>> {
  const response = await request('/api/transform_pipeline/relationship-lists', {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return readEnvelope<ActionResultEnvelope<RelListRecord>>(response)
}

/** 为受理中的清单冻结交付范围（图恢复后继续办理）。 */
export async function finalizeRelationshipList(
  id: number,
): Promise<ActionResultEnvelope<RelListRecord>> {
  const response = await request(
    `/api/transform_pipeline/relationship-lists/${id}/finalize`,
    { method: 'POST', body: JSON.stringify({}) },
  )
  return readEnvelope<ActionResultEnvelope<RelListRecord>>(response)
}

function filenameFromDisposition(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback
  const star = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(disposition)
  if (star?.[1]) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ''))
    } catch {
      /* fall through */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition)
  if (plain?.[1]) return plain[1].trim()
  return fallback
}

export function saveBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 给浏览器一点时间接管下载，再释放对象 URL。
  window.setTimeout(() => URL.revokeObjectURL(url), 2000)
}

/** 按清单编号（或台账 id）下载当次办理的 CSV，并触发浏览器下载。 */
export async function downloadRelationshipCsv(ref: string | number): Promise<string> {
  const response = await request(
    `/api/result_export/relationship-lists/${encodeURIComponent(String(ref))}/csv`,
  )
  if (!response.ok) {
    let detail = `关系清单 CSV 下载失败（HTTP ${response.status}）`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload?.detail) detail = payload.detail
    } catch {
      /* 非 JSON 错误体 */
    }
    throw new Error(detail)
  }
  const blob = await response.blob()
  const fallback = `关系清单-${ref}.csv`
  const filename = filenameFromDisposition(
    response.headers.get('content-disposition'),
    fallback,
  )
  saveBlobDownload(blob, filename)
  return filename
}
