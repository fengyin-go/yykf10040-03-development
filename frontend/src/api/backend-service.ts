import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  HandoverBoard,
  HandoverGap,
  InspectionRecord,
  OverviewResult,
  PageResult,
  SubmissionResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

/* ---------- 分期交接视图 ---------- */

async function readJson<T>(path: string, error: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  if (!response.ok) throw new Error(`${error}（${response.status}）`)
  return (await response.json()) as T
}

async function postAction<T>(path: string, body: Record<string, unknown>, error: string): Promise<T> {
  return readJson<T>(path, error, { method: 'POST', body: JSON.stringify({ values: body }) })
}

export function loadHandoverBoard(handoverNo: string): Promise<HandoverBoard> {
  return readJson<HandoverBoard>(
    `/api/completion/handover?handover_no=${encodeURIComponent(handoverNo)}`,
    '交接视图读取失败',
  )
}

export function claimGap(materialId: number, handler = '档案员'): Promise<ActionResult> {
  return postAction<ActionResult>(
    `/api/completion/handover/${materialId}/claim-gap`,
    { 领用人: handler },
    '领取缺口失败',
  )
}

export function submitReplacement(
  gapId: number,
  reportNo: string,
  reporter = '检测员',
): Promise<ActionResult> {
  return postAction<ActionResult>(
    `/api/completion/gaps/${gapId}/replacement`,
    { 报告编号: reportNo, 补件人: reporter },
    '提交补件失败',
  )
}

export function signHandoverMaterial(materialId: number): Promise<ActionResult> {
  return postAction<ActionResult>(
    `/api/completion/handover/${materialId}/sign`,
    { 签收人: '审核员' },
    '签收交接材料失败',
  )
}

export function signReportForMaterial(materialId: number, reportId: number): Promise<ActionResult> {
  return postAction<ActionResult>(
    `/api/completion/handover/${materialId}/sign-report/${reportId}`,
    { 签收人: '审核员' },
    '签收替代报告失败',
  )
}

export function submitInspection(
  handoverNo: string,
  mode: 'single' | 'whole',
): Promise<ActionResult & { entry?: InspectionRecord }> {
  return postAction<ActionResult & { entry?: InspectionRecord }>(
    `/api/completion/handover/${encodeURIComponent(handoverNo)}/inspections`,
    { 核验方式: mode, 申请人: '审核员' },
    '提交核验申请失败',
  )
}

export function continueInspection(
  inspectionId: number,
): Promise<ActionResult & { entry?: InspectionRecord }> {
  return postAction<ActionResult & { entry?: InspectionRecord }>(
    `/api/completion/inspections/${inspectionId}/continue`,
    { 审核员: '审核员' },
    '续办核验失败',
  )
}

export function loadInspectionReceipt(inspectionId: string): Promise<InspectionRecord> {
  return readJson<InspectionRecord>(
    `/api/completion/inspections/${encodeURIComponent(inspectionId)}`,
    '核验回执读取失败',
  )
}

export function loadInspections(): Promise<{ items: InspectionRecord[] }> {
  return readJson<{ items: InspectionRecord[] }>('/api/completion/inspections', '核验列表读取失败')
}

export function loadSubmission(handoverNo: string): Promise<SubmissionResult> {
  return readJson<SubmissionResult>(
    `/api/completion/handover/${encodeURIComponent(handoverNo)}/submission`,
    '送审清单读取失败',
  )
}

export function loadGaps(handoverNo: string): Promise<{ items: HandoverGap[] }> {
  return readJson<{ items: HandoverGap[] }>(
    `/api/completion/gaps?handover_no=${encodeURIComponent(handoverNo)}`,
    '缺口处理单读取失败',
  )
}
