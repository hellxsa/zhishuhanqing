<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { money, num, signPct, trendClass } from '../format'

const emit = defineEmits(['pick'])

const TYPE_LABEL = { stock: '股票', etf: 'ETF', fund: '基金' }

const data = ref(null)
const loading = ref(false)
const error = ref('')

const form = ref({ asset_type: 'stock', code: '', quantity: null, cost_price: null })
const adding = ref(false)
const formError = ref('')

// ---- 止盈止损 ----
const alerts = ref([])
const alertForm = ref({ asset_type: 'stock', code: '', kind: 'take_profit', price: null })
const alertError = ref('')
const addingAlert = ref(false)

const currentOf = computed(() => {
  const m = {}
  for (const r of data.value?.rows || []) m[r.code] = r
  return m
})

const alertTarget = computed(() => currentOf.value[alertForm.value.code])

async function loadAlerts() {
  try {
    const res = await api.alerts()
    alerts.value = res.rows || []
  } catch {
    // 告警失败不影响持仓主流程
  }
}

// ---- 定投计划 ----
const dca = ref(null)
const dcaForm = ref({ code: '', monthly_amount: null, day_of_month: 15 })
const dcaError = ref('')
const recForm = ref({ pid: null, date: '', amount: null, price: null })
const recError = ref('')
const expanded = ref(null)

async function loadDca() {
  try {
    dca.value = await api.dca()
  } catch {
    // 定投失败不影响持仓主流程
  }
}

async function addPlan() {
  dcaError.value = ''
  const f = dcaForm.value
  if (!f.code || !f.monthly_amount) {
    dcaError.value = '请填代码与月金额'
    return
  }
  try {
    await api.addDcaPlan({ asset_type: 'etf', code: f.code, monthly_amount: Number(f.monthly_amount), day_of_month: Number(f.day_of_month) })
    dcaForm.value = { code: '', monthly_amount: null, day_of_month: f.day_of_month }
    await loadDca()
  } catch (e) {
    dcaError.value = e.message
  }
}

/** 记一笔：预填今天/计划金额/现价，份额由后端按 amount/price 计算 */
function openRecord(plan) {
  expanded.value = expanded.value === plan.id ? null : plan.id
  if (expanded.value === plan.id) {
    recForm.value = {
      pid: plan.id,
      date: dca.value?.meta?.today || '',
      amount: plan.monthly_amount,
      price: plan.price || null,
    }
    recError.value = ''
  }
}

async function submitRecord() {
  recError.value = ''
  const f = recForm.value
  if (!f.amount || !f.price) {
    recError.value = '请填金额与成交价'
    return
  }
  try {
    await api.addDcaRecord(f.pid, { amount: Number(f.amount), price: Number(f.price), executed_at: f.date || undefined })
    expanded.value = null
    await loadDca()
  } catch (e) {
    recError.value = e.message
  }
}

async function removePlan(plan) {
  if (!confirm(`删除 ${plan.name} 的定投计划及其 ${plan.records.length} 笔执行记录？`)) return
  try {
    await api.removeDcaPlan(plan.id)
    await loadDca()
  } catch (e) {
    dcaError.value = e.message
  }
}

async function removeRec(rid) {
  try {
    await api.removeDcaRecord(rid)
    await loadDca()
  } catch (e) {
    recError.value = e.message
  }
}

// ---- 交易日记 ----
const journalOpen = ref(false)
const journal = ref(null)
const jForm = ref({ direction: 'buy', code: '', reason: '', expectation: '' })
const jError = ref('')
const reviewing = ref(null)
const rForm = ref({ result: '', review: '' })
const rError = ref('')

async function loadJournal() {
  try {
    journal.value = await api.journal({})
  } catch {
    // 日记失败不影响持仓主流程
  }
}

async function addJournalEntry() {
  jError.value = ''
  const f = jForm.value
  if (!f.code || !f.reason.trim()) {
    jError.value = '代码与理由必填——不写理由的交易不许进日记'
    return
  }
  try {
    await api.addJournal({
      direction: f.direction,
      code: f.code,
      reason: f.reason,
      expectation: f.expectation,
    })
    jForm.value = { direction: f.direction, code: '', reason: '', expectation: '' }
    await loadJournal()
  } catch (e) {
    jError.value = e.message
  }
}

function openReview(row) {
  reviewing.value = reviewing.value === row.id ? null : row.id
  rForm.value = { result: '', review: '' }
  rError.value = ''
}

async function submitReview(row) {
  rError.value = ''
  if (!rForm.value.result.trim()) {
    rError.value = '实际结果必须填写'
    return
  }
  try {
    await api.reviewJournal(row.id, { result: rForm.value.result, review: rForm.value.review })
    reviewing.value = null
    await loadJournal()
  } catch (e) {
    rError.value = e.message
  }
}

async function removeJournalEntry(id) {
  try {
    await api.removeJournal(id)
    await loadJournal()
  } catch (e) {
    jError.value = e.message
  }
}

function editAlert(row) {
  alertForm.value.code = row.code
  alertForm.value.asset_type = row.asset_type
  if (!alertForm.value.price) alertForm.value.price = null
}

async function addAlert() {
  alertError.value = ''
  const f = alertForm.value
  if (!f.code || !f.price) {
    alertError.value = '请填代码与价格'
    return
  }
  addingAlert.value = true
  try {
    await api.addAlert({ asset_type: f.asset_type, code: f.code, kind: f.kind, price: Number(f.price) })
    alertForm.value.price = null
    await loadAlerts()
  } catch (e) {
    alertError.value = e.message
  } finally {
    addingAlert.value = false
  }
}

async function removeAlert(id) {
  try {
    await api.removeAlert(id)
    await loadAlerts()
  } catch (e) {
    alertError.value = e.message
  }
}

async function load() {
  loading.value = true
  try {
    data.value = await api.portfolio()
    error.value = ''
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function add() {
  formError.value = ''
  const f = form.value
  if (!f.code || !f.quantity || !f.cost_price) {
    formError.value = '请填写完整'
    return
  }
  adding.value = true
  try {
    await api.addPosition(f.asset_type, f.code, Number(f.quantity), Number(f.cost_price))
    form.value = { asset_type: f.asset_type, code: '', quantity: null, cost_price: null }
    await load()
  } catch (e) {
    formError.value = e.message
  } finally {
    adding.value = false
  }
}

async function remove(row) {
  if (!confirm(`确认删除 ${row.name} 的持仓记录？`)) return
  try {
    await api.removePosition(row.id)
    await load()
  } catch (e) {
    error.value = e.message
  }
}

function pick(row) {
  if (row.asset_type === 'fund') return // 基金走 FundNav，不跳个股详情
  emit('pick', { code: row.code, name: row.name })
}

let timer = null

onMounted(() => {
  load()
  loadAlerts()
  loadDca()
  loadJournal()
  timer = setInterval(() => {
    load()
    loadAlerts()
    loadDca()
  }, 30000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div class="portfolio">
    <div class="cards" v-if="data">
      <div class="card">
        <div class="k">总市值</div>
        <div class="v mono">{{ money(data.summary.total_value) }}</div>
        <div class="s">{{ data.summary.count }} 笔持仓</div>
      </div>
      <div class="card">
        <div class="k">总盈亏</div>
        <div class="v mono" :class="trendClass(data.summary.total_pnl)">
          {{ money(data.summary.total_pnl) }}
        </div>
        <div class="s mono" :class="trendClass(data.summary.total_pnl_pct)">
          {{ signPct(data.summary.total_pnl_pct) }}
        </div>
      </div>
      <div class="card">
        <div class="k">当日盈亏</div>
        <div class="v mono" :class="trendClass(data.summary.day_pnl)">
          {{ money(data.summary.day_pnl) }}
        </div>
        <div class="s">按昨收 / 日增长率估算</div>
      </div>
      <div class="card">
        <div class="k">总成本</div>
        <div class="v mono">{{ money(data.summary.total_cost) }}</div>
        <div class="s">含股票、ETF、基金</div>
      </div>
    </div>

    <div class="panel add-panel">
      <div class="add-form">
        <select v-model="form.asset_type">
          <option value="stock">股票</option>
          <option value="etf">ETF</option>
          <option value="fund">基金</option>
        </select>
        <input v-model="form.code" placeholder="6 位代码" spellcheck="false" />
        <input v-model.number="form.quantity" type="number" placeholder="数量" />
        <input v-model.number="form.cost_price" type="number" step="0.0001" placeholder="成本价" />
        <button :disabled="adding" @click="add">{{ adding ? '添加中…' : '＋ 添加' }}</button>
        <span v-if="formError" class="form-err">{{ formError }}</span>
      </div>
    </div>

    <div class="panel alert-panel">
      <div class="alert-form">
        <span class="lbl">止盈止损</span>
        <select v-model="alertForm.asset_type" @change="alertForm.code = ''">
          <option value="stock">股票</option>
          <option value="etf">ETF</option>
          <option value="fund">基金(T-1)</option>
        </select>
        <input v-model="alertForm.code" placeholder="6 位代码" spellcheck="false" style="width: 90px" />
        <select v-model="alertForm.kind">
          <option value="take_profit">止盈（现价≥目标）</option>
          <option value="stop_loss">止损（现价≤目标）</option>
        </select>
        <input v-model.number="alertForm.price" type="number" step="0.0001" placeholder="目标价" style="width: 100px" />
        <button :disabled="addingAlert" @click="addAlert">{{ addingAlert ? '设置中…' : '设置' }}</button>
        <span v-if="alertTarget" class="cur mono">现价 {{ num(alertTarget.price, 3) }}</span>
        <span v-if="alertError" class="form-err">{{ alertError }}</span>
      </div>
      <div v-if="alerts.length" class="alert-list">
        <span v-for="a in alerts" :key="a.id" class="alert-chip" :class="{ hit: a.triggered }">
          <b>{{ a.name }}</b>
          {{ a.kind === 'take_profit' ? '止盈' : '止损' }} {{ a.target }}
          <template v-if="a.triggered"> · 已触发</template>
          <template v-else-if="a.distance_pct != null"> · 距离 {{ signPct(a.distance_pct) }}</template>
          <i class="rm" title="删除" @click="removeAlert(a.id)">✕</i>
        </span>
      </div>
    </div>

    <div class="panel dca-panel">
      <div class="dca-head">
        <span class="lbl">定投计划</span>
        <span v-if="dca?.summary" class="dca-sum mono">
          累计投入 {{ money(dca.summary.invested) }}
          <span :class="trendClass(dca.summary.pnl_pct)">{{ signPct(dca.summary.pnl_pct) }}</span>
          <template v-if="dca.summary.pending_count">
            · <span class="pend">{{ dca.summary.pending_count }} 个计划本月待投 {{ money(dca.summary.pending_amount) }}</span>
          </template>
        </span>
        <span class="dca-add">
          <input v-model="dcaForm.code" placeholder="6 位代码" spellcheck="false" style="width: 82px" />
          <input v-model.number="dcaForm.monthly_amount" type="number" placeholder="月金额" style="width: 76px" />
          <select v-model.number="dcaForm.day_of_month" style="width: 96px">
            <option v-for="d in 28" :key="d" :value="d">每月 {{ d }} 日</option>
          </select>
          <button @click="addPlan">＋ 建计划</button>
        </span>
        <span v-if="dcaError" class="form-err">{{ dcaError }}</span>
      </div>

      <div v-if="dca && dca.rows.length" class="dca-cards">
        <div v-for="pl in dca.rows" :key="pl.id" class="dca-card">
          <div class="dca-row1">
            <b>{{ pl.name }}</b>
            <span class="cd mono">{{ pl.code }}</span>
            <span class="tag" :class="{ ok: pl.done_this_month, due: !pl.done_this_month && pl.next.due, wait: !pl.done_this_month && !pl.next.due }">
              {{ pl.done_this_month ? '本期已投 ✓' : `${pl.next.label} ${pl.next.date.slice(5)}` }}
            </span>
            <span class="ops">
              <button class="mini" @click="openRecord(pl)">{{ expanded === pl.id ? '收起' : '记一笔' }}</button>
              <button class="mini danger" @click="removePlan(pl)">删</button>
            </span>
          </div>
          <div class="dca-row2 mono">
            <span>月投 <b>{{ money(pl.monthly_amount) }}</b></span>
            <span>累计 <b>{{ money(pl.invested) }}</b> / {{ pl.shares }} 份</span>
            <span>摊薄 <b>{{ num(pl.avg_cost, 4) }}</b> → 现价 <b :class="trendClass(pl.pnl_pct)">{{ num(pl.price, 3) }}</b></span>
            <span>市值 <b>{{ money(pl.market_value) }}</b></span>
            <span :class="trendClass(pl.pnl_pct)"><b>{{ signPct(pl.pnl_pct) }}</b></span>
          </div>

          <div v-if="expanded === pl.id" class="rec-form">
            <input v-model="recForm.date" type="date" />
            <input v-model.number="recForm.amount" type="number" placeholder="金额" style="width: 90px" />
            <input v-model.number="recForm.price" type="number" step="0.0001" placeholder="成交价" style="width: 90px" />
            <button :disabled="!recForm.amount || !recForm.price" @click="submitRecord">入库</button>
            <span v-if="recForm.amount && recForm.price" class="mono dim-txt">
              ≈ {{ Math.round(recForm.amount / recForm.price * 100) / 100 }} 份
            </span>
            <span v-if="recError" class="form-err">{{ recError }}</span>
          </div>

          <div v-if="pl.records.length" class="rec-list mono">
            <span v-for="r in pl.records.slice(0, 5)" :key="r.id" class="rec-chip">
              {{ r.executed_at }} 投 {{ r.amount }} @{{ r.price }} → {{ r.quantity }} 份
              <i class="rm" title="删除记录" @click="removeRec(r.id)">✕</i>
            </span>
          </div>
        </div>
      </div>
      <div v-else class="empty-mini">还没有定投计划，右侧建一个（如 510880 / 2000 / 每月 15 日）</div>
    </div>

    <div class="panel journal-panel">
      <div class="journal-head" @click="journalOpen = !journalOpen">
        <span class="lbl">交易日记</span>
        <span v-if="journal" class="hint">
          {{ journal.meta.count }} 条
          <template v-if="journal.meta.overdue"> · <span class="overdue">{{ journal.meta.overdue }} 条该复盘了</span></template>
          <template v-else-if="journal.meta.unreviewed"> · {{ journal.meta.unreviewed }} 条未复盘</template>
        </span>
        <span class="toggle">{{ journalOpen ? '收起 ▲' : '展开 ▼' }}</span>
      </div>

      <div v-if="journalOpen" class="journal-body">
        <div class="j-form">
          <select v-model="jForm.direction" style="width: 70px">
            <option value="buy">买入</option>
            <option value="sell">卖出</option>
          </select>
          <input v-model="jForm.code" placeholder="6 位代码" spellcheck="false" style="width: 88px" />
          <input v-model="jForm.reason" placeholder="买入/卖出理由（必填）" style="flex: 1; min-width: 150px" />
          <input v-model="jForm.expectation" placeholder="预期目标 / 止损位" style="flex: 1; min-width: 130px" />
          <button @click="addJournalEntry">记录</button>
        </div>
        <div v-if="jError" class="form-err">{{ jError }}</div>

        <div v-for="r in journal?.rows || []" :key="r.id" class="j-item" :class="{ overdue: r.needs_review }">
          <div class="j-row1">
            <span class="dir" :class="r.direction">{{ r.direction === 'buy' ? '买' : '卖' }}</span>
            <b>{{ r.name }}</b>
            <span class="mono dim-txt">{{ r.trade_date }}</span>
            <span v-if="r.needs_review" class="flag">持有 {{ r.holding_days }} 天，该复盘了</span>
            <span class="ops">
              <button v-if="!r.result" class="mini" @click="openReview(r)">复盘</button>
              <button class="mini danger" @click="removeJournalEntry(r.id)">删</button>
            </span>
          </div>
          <div class="j-row2">
            <span>理由：{{ r.reason }}</span>
            <span v-if="r.expectation">预期：{{ r.expectation }}</span>
          </div>
          <div v-if="r.result" class="j-row2 done">
            <span>结果：{{ r.result }}</span>
            <span v-if="r.review">复盘：{{ r.review }}</span>
          </div>

          <div v-if="reviewing === r.id" class="rec-form">
            <input v-model="rForm.result" placeholder="实际结果（必填，如 +8% 止盈 / -12% 止损）" style="flex: 1; min-width: 160px" />
            <input v-model="rForm.review" placeholder="复盘心得" style="flex: 1; min-width: 140px" />
            <button @click="submitReview(r)">保存</button>
            <span v-if="rError" class="form-err">{{ rError }}</span>
          </div>
        </div>
        <div v-if="journal && !journal.rows.length" class="empty-mini">
          还没有交易记录。下次买入前先写一句理由——这是给自己上的纪律。
        </div>
      </div>
    </div>

    <div class="panel table-panel">
      <div class="panel-body">
        <table v-if="data && data.rows.length">
          <thead>
            <tr>
              <th style="width: 150px">资产</th>
              <th>数量</th>
              <th>成本</th>
              <th>现价</th>
              <th>市值</th>
              <th>盈亏</th>
              <th>盈亏%</th>
              <th>当日盈亏</th>
              <th style="width: 34px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in data.rows" :key="r.id" @click="pick(r)">
              <td>
                <span class="tag">{{ TYPE_LABEL[r.asset_type] || r.asset_type }}</span>
                <span class="nm">{{ r.name }}</span>
                <span class="cd mono">{{ r.code }}</span>
              </td>
              <td class="mono">{{ r.quantity }}</td>
              <td class="mono">{{ num(r.cost_price, 4) }}</td>
              <td class="mono" :class="trendClass(r.day_pct)">{{ num(r.price, 3) }}</td>
              <td class="mono">{{ money(r.market_value) }}</td>
              <td class="mono" :class="trendClass(r.pnl)">{{ money(r.pnl) }}</td>
              <td class="mono" :class="trendClass(r.pnl_pct)">{{ signPct(r.pnl_pct) }}</td>
              <td class="mono" :class="trendClass(r.day_pnl)">{{ money(r.day_pnl) }}</td>
              <td>
                <span class="bell" title="设止盈止损" @click.stop="editAlert(r)">警</span>
                <span class="del" title="删除" @click.stop="remove(r)">×</span>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty">{{ loading ? '加载中…' : '还没有持仓，先添加一笔' }}</div>
      </div>
    </div>

    <div v-if="error" class="banner">{{ error }}</div>
  </div>
</template>

<style scoped>
.portfolio {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: relative;
}

.cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
}

.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
}

.k {
  font-size: 10px;
  color: var(--muted);
  margin-bottom: 4px;
}

.v {
  font-size: 18px;
  font-weight: 500;
}

.s {
  font-size: 10px;
  color: var(--dim);
  margin-top: 3px;
}

.add-panel {
  padding: 8px 12px;
}

.add-form {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.add-form input,
.add-form select {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 9px;
  outline: none;
}

.add-form input:focus,
.add-form select:focus {
  border-color: var(--accent);
}

.add-form input[type='number'] {
  width: 110px;
}

.form-err {
  color: var(--up);
  font-size: 11px;
}

.journal-panel {
  padding: 8px 12px;
}

.journal-head {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}

.journal-head .lbl {
  font-size: 11px;
  color: var(--muted);
}

.journal-head .hint {
  font-size: 11px;
  color: var(--dim);
}

.overdue {
  color: #e8b339;
}

.journal-head .toggle {
  margin-left: auto;
  font-size: 11px;
  color: var(--dim);
}

.journal-body {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.j-form {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.j-form input,
.j-form select {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 9px;
  outline: none;
}

.j-form button {
  padding: 5px 14px;
}

.j-item {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 10px;
  background: var(--bg);
}

.j-item.overdue {
  border-color: rgba(232, 179, 57, 0.5);
  background: rgba(232, 179, 57, 0.06);
}

.j-row1 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.j-row1 b {
  font-weight: 500;
}

.dir {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
}

.dir.buy {
  color: #ff8a99;
  background: rgba(245, 69, 92, 0.12);
}

.dir.sell {
  color: #7ee2b8;
  background: rgba(23, 178, 106, 0.12);
}

.flag {
  color: #e8b339;
  font-size: 11px;
}

.j-row1 .ops {
  margin-left: auto;
  display: flex;
  gap: 5px;
}

.j-row2 {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 4px;
  font-size: 11px;
  color: var(--muted);
}

.j-row2.done span {
  color: #7ee2b8;
}

.j-row2.done span + span {
  color: var(--dim);
}

.dca-panel {
  padding: 8px 12px;
}

.dca-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.dca-head .lbl {
  font-size: 11px;
  color: var(--muted);
}

.dca-sum {
  font-size: 11px;
  color: var(--muted);
}

.pend {
  color: #e8b339;
}

.dca-add {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 5px;
}

.dca-add input,
.dca-add select {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 8px;
  outline: none;
}

.dca-add button {
  padding: 4px 12px;
}

.dca-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}

.dca-card {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 12px;
}

.dca-row1 {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
}

.dca-row1 b {
  font-weight: 500;
}

.dca-row1 .tag.ok {
  color: #17b26a;
}

.dca-row1 .tag.due {
  color: #ff8a99;
}

.dca-row1 .tag.wait {
  color: #e8b339;
}

.ops {
  margin-left: auto;
  display: flex;
  gap: 5px;
}

.mini {
  padding: 2px 10px;
  font-size: 11px;
}

.mini.danger {
  color: var(--dim);
}

.mini.danger:hover {
  color: var(--up);
}

.dca-row2 {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 6px;
  font-size: 11px;
  color: var(--muted);
}

.dca-row2 b {
  color: var(--text);
  font-weight: 400;
}

.rec-form {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.rec-form input {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--panel-2, #131926);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 8px;
  outline: none;
}

.rec-form button {
  padding: 4px 12px;
}

.dim-txt {
  font-size: 11px;
  color: var(--dim);
}

.rec-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.rec-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--muted);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 2px 9px;
}

.alert-panel {
  padding: 8px 12px;
}

.alert-form {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.alert-form .lbl {
  font-size: 11px;
  color: var(--muted);
}

.alert-form input,
.alert-form select {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 9px;
  outline: none;
}

.alert-form input:focus,
.alert-form select:focus {
  border-color: var(--accent);
}

.alert-form button {
  padding: 5px 14px;
}

.cur {
  font-size: 11px;
  color: var(--dim);
}

.alert-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.alert-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 3px 10px;
}

.alert-chip b {
  color: var(--text);
  font-weight: 400;
}

.alert-chip.hit {
  border-color: rgba(245, 69, 92, 0.5);
  color: #ff8a99;
  animation: blink 1.4s ease-in-out infinite;
}

@keyframes blink {
  0%,
  100% {
    background: var(--bg);
  }
  50% {
    background: rgba(245, 69, 92, 0.14);
  }
}

.rm {
  font-style: normal;
  color: var(--dim);
  cursor: pointer;
}

.rm:hover {
  color: var(--up);
}

.bell {
  color: var(--dim);
  padding: 0 4px;
  font-size: 11px;
  border: 1px solid var(--border);
  border-radius: 4px;
  margin-right: 3px;
}

.bell:hover {
  color: var(--accent);
  border-color: var(--accent);
}

.table-panel {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

tbody tr {
  cursor: pointer;
}

.nm {
  display: inline-block;
  max-width: 110px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}

.cd {
  margin-left: 5px;
  font-size: 10px;
  color: var(--dim);
}

.del {
  color: var(--dim);
  padding: 0 3px;
  font-size: 14px;
}

.del:hover {
  color: var(--up);
}

.banner {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 6px 12px;
  border-radius: 6px;
  background: rgba(245, 69, 92, 0.1);
  border: 1px solid rgba(245, 69, 92, 0.3);
  color: #ff8a99;
  font-size: 12px;
}

@media (max-width: 1180px) {
  .cards {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
