/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 分区交接视图里的单条验收材料。 */
export type HandoverItem = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  分区: string
  交接单编号: string
  移交申请: string
  验收材料编号: string
  材料名称: string
  缺口单号: string
  补件报告编号?: string
  签收人?: string
  签收日期?: string
  原件收到日?: string
  核验日期?: string
  核验版本?: string
  交接状态: '已收' | '可核验' | '待原件'
  仍待原件: boolean
  可核验: boolean
  核验提示: string
  缺口: null | {
    id: number
    缺口单号: string
    缺口状态: string
    领取日期: string
    补件回执: { 报告编号: string; 报告版本: string; 补件人: string; 补件日期: string }[]
  }
}

export type HandoverBoard = {
  handover_no: string
  partition: string
  application: string
  items: HandoverItem[]
  pending: HandoverItem[]
  claimed: HandoverItem[]
  receipts: { 缺口单号: string; 验收材料编号: string; 回执: Record<string, string>[] }[]
  counts: { 已收?: number; 可核验?: number; 待原件?: number }
}

export type HandoverGap = {
  id: number
  status: string
  分区: string
  交接单编号: string
  移交申请: string
  验收材料编号: string
  缺口单号: string
  缺口状态: string
  领用人: string
  领取日期: string
  补件回执: { 报告编号: string; 报告版本: string; 补件人: string; 补件日期: string }[]
}

export type InspectionRecord = {
  id: number
  status: string
  交接单编号: string
  分区: string
  移交申请: string
  核验方式: 'single' | 'whole'
  核验状态: '进行中' | '部分核验' | '已核验' | '已撤回'
  申请人: string
  申请日期: string
  覆盖材料: number[]
  核验记录: { 验收材料编号: string; 报告编号: string; 报告版本: string; 核验方式: string }[]
  采用文件: string[]
  按原编号?: string
  实际核验版本?: InspectionRecord['核验记录']
}

export type SubmissionResult = {
  ok: boolean
  message: string
  application?: string
  partition?: string
  核验单?: number
  按原编号?: string
  items: {
    验收材料编号: string
    采用文件: string
    采用版本: string
    签收人: string
    核验日期: string
  }[]
}
