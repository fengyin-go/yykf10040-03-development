<template>
  <section class="page handover-page" data-testid="handover-page">
    <header class="page-head">
      <div>
        <h2>分区交接</h2>
        <p class="page-desc">
          按分区移交申请核对验收材料：待补事项先领成分区证据缺口处理单，补齐签收后申请核验，
          核验通过再出正式送审清单。
        </p>
      </div>
      <div class="page-actions">
        <label class="filter-item">
          <span>交接单编号</span>
          <input v-model="handoverNo" data-testid="handover-no" placeholder="如 HAND-A-001" @keyup.enter="reload" />
        </label>
        <button class="btn" data-testid="handover-refresh" type="button" @click="reload">刷新交接视图</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="handover-error">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-text" role="status" data-testid="handover-notice">{{ notice }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">待补事项</span>
        <strong class="stat-value" data-testid="count-pending">{{ board?.pending.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已领事项</span>
        <strong class="stat-value" data-testid="count-claimed">{{ board?.claimed.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已收</span>
        <strong class="stat-value" data-testid="count-received">{{ board?.counts['已收'] ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">可核验</span>
        <strong class="stat-value" data-testid="count-verifiable">{{ board?.counts['可核验'] ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">仍待原件</span>
        <strong class="stat-value" data-testid="count-original">{{ board?.counts['待原件'] ?? 0 }}</strong>
      </article>
    </div>

    <section class="handover-columns">
      <article class="handover-column" data-testid="pending-column">
        <h3>待补事项</h3>
        <p class="column-desc">还没有缺口处理单，档案员可以先领取。</p>
        <ul class="handover-list">
          <li v-for="item in board?.pending ?? []" :key="item.id" class="handover-card" data-testid="pending-item">
            <div class="card-head">
              <strong>{{ item.验收材料编号 }}</strong>
              <span class="tag">{{ item.交接状态 }}</span>
            </div>
            <p>{{ item.材料名称 }}</p>
            <p class="muted">{{ item.核验提示 || '待领取缺口处理单' }}</p>
            <button
              class="btn primary"
              type="button"
              :data-testid="`claim-gap-${item.id}`"
              @click="claim(item)"
            >
              领取分区证据缺口处理单
            </button>
          </li>
          <li v-if="!(board?.pending ?? []).length" class="empty-state">没有待补事项</li>
        </ul>
      </article>

      <article class="handover-column" data-testid="claimed-column">
        <h3>已领事项</h3>
        <p class="column-desc">凭缺口单补件，原件到馆并签收后可核验。</p>
        <ul class="handover-list">
          <li v-for="item in board?.claimed ?? []" :key="item.id" class="handover-card" data-testid="claimed-item">
            <div class="card-head">
              <strong>{{ item.验收材料编号 }}</strong>
              <span class="tag" :data-state="item.交接状态">{{ item.交接状态 }}</span>
            </div>
            <p>{{ item.材料名称 }}</p>
            <p class="muted">
              缺口单 {{ item.缺口?.缺口单号 || '—' }} · {{ item.缺口?.缺口状态 || '—' }}
            </p>
            <p class="muted">{{ item.核验提示 || '材料已就绪，可申请核验' }}</p>
            <div class="row-actions">
              <button
                v-if="item.缺口 && item.缺口.缺口状态 !== '已关闭'"
                class="btn"
                type="button"
                :data-testid="`replacement-${item.id}`"
                @click="openReplacement(item)"
              >
                检测报告补件
              </button>
              <button
                v-if="item.交接状态 !== '已收'"
                class="btn"
                type="button"
                :data-testid="`sign-${item.id}`"
                @click="signMaterial(item)"
              >
                登记签收
              </button>
              <button
                v-for="receiptRow in item.缺口?.补件回执 ?? []"
                :key="`${receiptRow.报告编号}-${receiptRow.报告版本}`"
                class="link"
                type="button"
                :data-testid="`receipt-${item.id}-${receiptRow.报告编号}`"
                @click="openReceiptForItem()"
              >
                {{ receiptRow.报告编号 }} 回执
              </button>
            </div>
          </li>
          <li v-if="!(board?.claimed ?? []).length" class="empty-state">还没有领取缺口处理单</li>
        </ul>
      </article>
    </section>

    <section class="handover-actions" data-testid="inspection-actions">
      <h3>材料核验</h3>
      <div class="row-actions">
        <button class="btn primary" data-testid="submit-single" type="button" :disabled="busy" @click="submit('single')">
          分开核验已收材料
        </button>
        <button class="btn" data-testid="submit-whole" type="button" :disabled="busy" @click="submit('whole')">
          等齐合办核验
        </button>
        <button
          v-if="inspection && inspection['核验状态'] !== '已核验'"
          class="btn"
          data-testid="continue-inspection"
          type="button"
          :disabled="busy"
          @click="continueCurrent"
        >
          续办核验
        </button>
        <button class="btn" data-testid="load-submission" type="button" @click="loadSubmissionList">
          查看送审清单
        </button>
      </div>
      <p v-if="inspection" class="muted" data-testid="inspection-status">
        核验单 {{ inspection.id }} · {{ inspection['核验方式'] === 'single' ? '分开核验' : '等齐合办' }}
        · {{ inspection['核验状态'] }} · 覆盖 {{ inspection['覆盖材料'].length }} 项
      </p>
    </section>

    <section v-if="submission" class="handover-submission" data-testid="submission">
      <h3>正式送审清单</h3>
      <p :class="submission.ok ? 'muted' : 'error-text'">{{ submission.message }}</p>
      <div v-if="submission.ok" class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>验收材料</th><th>采用文件</th><th>采用版本</th><th>签收人</th></tr>
        </thead>
        <tbody>
          <tr v-for="entry in submission.items" :key="entry.验收材料编号">
            <td>{{ entry.验收材料编号 }}</td>
            <td>{{ entry.采用文件 }}</td>
            <td>{{ entry.采用版本 }}</td>
            <td>{{ entry.签收人 }}</td>
          </tr>
        </tbody>
      </table></div>
    </section>

    <section v-if="receipt" class="handover-submission" data-testid="inspection-receipt">
      <h3>核验回执 · 按原编号 {{ receipt['按原编号'] }}</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>验收材料</th><th>报告编号</th><th>报告版本</th><th>核验方式</th></tr>
        </thead>
        <tbody>
          <tr v-for="record in receipt['核验记录']" :key="`${record.验收材料编号}-${record.报告版本}`">
            <td>{{ record.验收材料编号 }}</td>
            <td>{{ record.报告编号 }}</td>
            <td>{{ record.报告版本 }}</td>
            <td>{{ record.核验方式 }}</td>
          </tr>
        </tbody>
      </table></div>
    </section>

    <div v-if="replacing" class="modal-backdrop" data-testid="replacement-modal">
      <form class="modal" @submit.prevent="submitReplacementForm">
        <h3>检测报告补件 · {{ replacing.缺口?.缺口单号 }}</h3>
        <label class="create-field">
          <span>报告编号</span>
          <input v-model="replacementReportNo" data-testid="replacement-report-no" placeholder="如 T2" />
        </label>
        <p class="muted">只接受同分区、同编号、已签发的报告；B区同名草稿或未签发文件不能关闭缺口。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="replacing = null">取消</button>
          <button class="btn primary" data-testid="submit-replacement" type="submit" :disabled="busy">
            提交补件
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  claimGap,
  continueInspection,
  loadHandoverBoard,
  loadInspectionReceipt,
  loadSubmission,
  signHandoverMaterial,
  submitInspection,
  submitReplacement,
} from '@/api/backend-service'
import type {
  HandoverBoard,
  HandoverItem,
  InspectionRecord,
  SubmissionResult,
} from '@/data/types'

const handoverNo = ref('HAND-A-001')
const board = ref<HandoverBoard | null>(null)
const inspection = ref<InspectionRecord | null>(null)
const submission = ref<SubmissionResult | null>(null)
const receipt = ref<InspectionRecord | null>(null)
const replacing = ref<HandoverItem | null>(null)
const replacementReportNo = ref('')
const busy = ref(false)
const errorMessage = ref('')
const notice = ref('')

function flash(message: string) {
  notice.value = message
  errorMessage.value = ''
}

function fail(error: unknown, fallback: string) {
  errorMessage.value = error instanceof Error ? error.message : fallback
  notice.value = ''
}

function currentInspectionId(): number | null {
  return inspection.value?.id ?? null
}

async function reload() {
  errorMessage.value = ''
  try {
    board.value = await loadHandoverBoard(handoverNo.value.trim())
    submission.value = null
    receipt.value = null
  } catch (error) {
    fail(error, '交接视图读取失败')
  }
}

async function claim(item: HandoverItem) {
  busy.value = true
  try {
    const result = await claimGap(item.id)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reload()
  } catch (error) {
    fail(error, '领取缺口失败')
  } finally {
    busy.value = false
  }
}

function openReplacement(item: HandoverItem) {
  replacing.value = item
  replacementReportNo.value = ''
}

async function submitReplacementForm() {
  const gap = replacing.value?.缺口
  if (!gap) return
  busy.value = true
  try {
    const result = await submitReplacement(gap.id, replacementReportNo.value)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    replacing.value = null
    await reload()
  } catch (error) {
    fail(error, '提交补件失败')
  } finally {
    busy.value = false
  }
}

async function signMaterial(item: HandoverItem) {
  busy.value = true
  try {
    const result = await signHandoverMaterial(item.id)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reload()
  } catch (error) {
    fail(error, '签收失败')
  } finally {
    busy.value = false
  }
}

async function submit(mode: 'single' | 'whole') {
  busy.value = true
  try {
    const result = await submitInspection(handoverNo.value.trim(), mode)
    if (!result.ok) throw new Error(result.message)
    inspection.value = result.entry ?? null
    flash(result.message)
    await refreshBoard()
  } catch (error) {
    fail(error, '提交核验申请失败')
  } finally {
    busy.value = false
  }
}

async function continueCurrent() {
  const id = currentInspectionId()
  if (!id) return
  busy.value = true
  try {
    const result = await continueInspection(id)
    if (!result.ok) throw new Error(result.message)
    inspection.value = result.entry ?? null
    flash(result.message)
    await refreshBoard()
  } catch (error) {
    fail(error, '续办核验失败')
  } finally {
    busy.value = false
  }
}

/** 只刷新看板，不清空核验单/送审清单，便于核对“办到哪一步、采用哪一版”。 */
async function refreshBoard() {
  board.value = await loadHandoverBoard(handoverNo.value.trim())
}

async function loadSubmissionList() {
  try {
    submission.value = await loadSubmission(handoverNo.value.trim())
    receipt.value = null
  } catch (error) {
    fail(error, '送审清单读取失败')
  }
}

async function openReceipt(reportNo: string) {
  try {
    receipt.value = await loadInspectionReceipt(reportNo)
    submission.value = null
  } catch (error) {
    fail(error, '核验回执读取失败')
  }
}

/** 回执按钮优先按核验单号打开；没有核验单时退回按原交接单编号查。 */
async function openReceiptForItem() {
  const key = inspection.value ? String(inspection.value.id) : handoverNo.value.trim()
  await openReceipt(key)
}

onMounted(reload)
</script>

<style scoped>
.handover-columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
  margin: 16px 0;
}
.handover-column {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
}
.handover-column h3 {
  margin: 0 0 4px;
}
.column-desc {
  margin: 0 0 12px;
  font-size: 12px;
  color: var(--muted);
}
.handover-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.handover-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.tag {
  font-size: 12px;
  border-radius: 999px;
  padding: 2px 10px;
  background: #e6ede7;
  color: #173c32;
}
.tag[data-state='待原件'] {
  background: #fde7d8;
  color: #8a4b1e;
}
.tag[data-state='可核验'] {
  background: #dbecdf;
  color: #16543a;
}
.tag[data-state='已收'] {
  background: #dbe7f7;
  color: #1c3f75;
}
.handover-card p {
  margin: 0;
  font-size: 13px;
}
.muted {
  color: var(--muted);
  font-size: 12px;
  margin: 0;
}
.notice-text {
  color: #1c5136;
  font-size: 13px;
}
.handover-actions {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
  margin: 16px 0;
}
.handover-actions h3 {
  margin: 0 0 10px;
}
.handover-submission {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
  margin: 16px 0;
}
.handover-submission h3 {
  margin: 0 0 10px;
}
</style>
