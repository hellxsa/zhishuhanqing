<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from './api'
import IndexBar from './components/IndexBar.vue'
import SummaryCards from './components/SummaryCards.vue'
import WatchList from './components/WatchList.vue'
import MarketTable from './components/MarketTable.vue'
import KLineChart from './components/KLineChart.vue'
import IntradayChart from './components/IntradayChart.vue'
import RankList from './components/RankList.vue'
import ReviewView from './views/ReviewView.vue'
import ScreenerView from './views/ScreenerView.vue'
import StockDetail from './views/StockDetail.vue'
import FundView from './views/FundView.vue'
import PortfolioView from './views/PortfolioView.vue'
import AlertBanner from './components/AlertBanner.vue'
import ValuationView from './views/ValuationView.vue'
import { num, signPct, trendClass } from './format'

const indexes = ref([])
const summary = ref(null)
const watchRows = ref([])
const spotRows = ref([])
const klineRows = ref([])
const active = ref(null)
const loadingKline = ref(false)
const error = ref('')
const phase = ref('')
const provider = ref('')
const updatedAt = ref('')

const sort = ref('amount')
const order = ref('desc')
const view = ref('portfolio')
const withFinance = ref(false)
const chartMode = ref('daily')
const intraday = ref(null)
const loadingIntraday = ref(false)
const rankData = ref({})
const rankTab = ref('gain')
const alerts = ref([])
const ignoredAlerts = ref(new Set())

const TABS = [
  { key: 'gain', label: '涨幅榜', metric: 'pct_chg' },
  { key: 'lose', label: '跌幅榜', metric: 'pct_chg' },
  { key: 'flow', label: '资金流入', metric: 'main_net_inflow' },
  { key: 'turnover', label: '成交额', metric: 'amount' },
]

const phaseLabel = computed(
  () =>
    ({ trading: '交易中', post_close: '已收盘', pre_open: '盘前', lunch_break: '午间休市', closed: '休市' }[
      phase.value
    ] || phase.value)
)

const rankRows = computed(() => rankData.value[rankTab.value] || [])

const activeTab = computed(() => TABS.find((t) => t.key === rankTab.value))

let timer = null

async function loadIntraday() {
  if (!active.value) return
  loadingIntraday.value = true
  try {
    intraday.value = await api.intraday(active.value.code)
  } catch (e) {
    intraday.value = null
  } finally {
    loadingIntraday.value = false
  }
}

async function loadKline(stock) {
  if (!stock) return
  loadingKline.value = true
  try {
    const days = 120
    const data = await api.kline(stock.code, days)
    klineRows.value = data.rows
  } catch (e) {
    error.value = `K线加载失败：${e.message}`
    klineRows.value = []
  } finally {
    loadingKline.value = false
  }
}

async function loadQuotes(force = false) {
  try {
    const [spotRes, watchRes, sumRes, idxRes, rankRes] = await Promise.all([
      api.spot({ sort: sort.value, order: order.value, limit: 100, force, with_finance: withFinance.value }),
      api.watchlist(force),
      api.summary(force),
      api.index(),
      api.rank(20, force),
    ])
    spotRows.value = spotRes.rows
    watchRows.value = watchRes.rows
    summary.value = sumRes.summary
    phase.value = sumRes.meta.phase
    provider.value = sumRes.meta.provider
    indexes.value = idxRes.rows
    rankData.value = rankRes
    updatedAt.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
    error.value = ''

    if (!active.value && watchRes.rows.length) {
      selectStock(watchRes.rows[0])
    }
  } catch (e) {
    error.value = e.message
  }
}

function selectStock(stock) {
  if (!stock) return
  const changed = active.value?.key !== stock.key
  active.value = stock
  if (changed) intraday.value = null
  if (changed || !klineRows.value.length) loadKline(stock)
  if (chartMode.value === 'intraday') loadIntraday()
}

async function addWatch(payload) {
  const { code, group } = typeof payload === 'string' ? { code: payload, group: undefined } : payload
  try {
    await api.addWatch(code, group)
    await loadQuotes(true)
  } catch (e) {
    error.value = e.message
  }
}

async function onWatchGroup({ key, group }) {
  try {
    await api.setWatchGroup(key, group)
    await loadQuotes(false)
  } catch (e) {
    error.value = e.message
  }
}

async function removeWatch(key) {
  try {
    await api.removeWatch(key)
    if (active.value?.key === key) active.value = null
    await loadQuotes(true)
  } catch (e) {
    error.value = e.message
  }
}

/** 复盘/选股视图里点股票：切回盯盘并定位到该票 */
function onReviewPick(payload) {
  if (!payload?.code) return
  if (payload.key && payload.price != null) {
    selectStock(payload)
    view.value = 'watch'
    return
  }
  const hit =
    spotRows.value.find((r) => r.code === payload.code) ||
    Object.values(rankData.value).flat().find((r) => r.code === payload.code)
  selectStock(hit || { code: payload.code, name: payload.name, key: payload.code })
  view.value = 'watch'
}

function onSortChange({ sort: s, order: o }) {  sort.value = s
  order.value = o
  api
    .spot({ sort: s, order: o, limit: 100, with_finance: withFinance.value })
    .then((res) => {
      spotRows.value = res.rows
    })
    .catch((e) => {
      error.value = e.message
    })
}

/** 表格勾选了 ROE / 行业等列，需要补财务字段后重新拉取 */
function onNeedFinance() {
  if (withFinance.value) return
  withFinance.value = true
  api
    .spot({ sort: sort.value, order: order.value, limit: 100, with_finance: true })
    .then((res) => {
      spotRows.value = res.rows
    })
    .catch((e) => {
      error.value = e.message
    })
}

function schedule() {
  clearInterval(timer)
  const period = phase.value === 'trading' ? 3000 : 30000
  timer = setInterval(() => loadQuotes(false), period)
}

let intradayTimer = null
watch(chartMode, (v) => {
  if (v === 'intraday' && view.value === 'watch' && !intraday.value) loadIntraday()
})

/** 基金视图（持仓/龙虎榜）点股票：切到详情页 */
function onFundPick(payload) {
  if (!payload?.code) return
  const hit =
    spotRows.value.find((r) => r.code === payload.code) ||
    Object.values(rankData.value).flat().find((r) => r.code === payload.code)
  selectStock(hit || { code: payload.code, name: payload.name, key: payload.code })
  view.value = 'detail'
}

// ---------------- 止盈止损告警 ----------------

const notifiedAlerts = new Set()

/** 系统通知：每条告警按 (id, triggered_at) 只弹一次 */
function notifyTriggered(rows) {
  for (const a of rows) {
    if (!a.triggered) continue
    const key = `${a.id}:${a.triggered_at}`
    if (notifiedAlerts.has(key)) continue
    notifiedAlerts.add(key)
    const kind = a.kind === 'take_profit' ? '止盈' : '止损'
    if ('Notification' in window) {
      if (Notification.permission === 'granted') {
        new Notification(`⚠️ ${kind}触发：${a.name}`, {
          body: `现价 ${a.price} ${a.kind === 'take_profit' ? '达到' : '跌破'}目标 ${a.target}`,
          tag: key,
        })
      } else if (Notification.permission !== 'denied') {
        Notification.requestPermission()
      }
    }
  }
}

async function loadAlerts() {
  try {
    const res = await api.alerts()
    alerts.value = res.rows || []
    notifyTriggered(alerts.value)
  } catch {
    // 告警失败不影响主流程
  }
}

function removeAlert(id) {
  api.removeAlert(id).then(loadAlerts).catch(() => {})
}

function dismissAlert(id) {
  ignoredAlerts.value.add(id)
  ignoredAlerts.value = new Set(ignoredAlerts.value)
}

const visibleAlerts = computed(() => alerts.value.filter((a) => !ignoredAlerts.value.has(a.id)))

function onAlertPick(payload) {
  onFundPick(payload)
}

let alertTimer = null
function scheduleAlerts() {
  loadAlerts()
  alertTimer = setInterval(() => {
    if (phase.value === 'trading') loadAlerts()
  }, 15000)
}

function scheduleIntraday() {
  clearInterval(intradayTimer)
  intradayTimer = setInterval(() => {
    if (chartMode.value === 'intraday' && view.value === 'watch' && phase.value === 'trading') {
      loadIntraday()
    }
  }, 30000)
}

onMounted(async () => {
  await loadQuotes(false)
  schedule()
  scheduleIntraday()
  scheduleAlerts()
})

onBeforeUnmount(() => {
  clearInterval(timer)
  clearInterval(intradayTimer)
  clearInterval(alertTimer)
})
</script>

<template>
  <div class="app">
    <header>
      <div class="top">
        <div class="brand">
          <span class="dot" :class="phase === 'trading' ? 'live' : ''"></span>
          A股研究终端
          <span class="ver">v0.2</span>
        </div>

        <div class="view-tabs">
          <button :class="{ on: view === 'portfolio' }" @click="view = 'portfolio'">持仓</button>
          <button :class="{ on: view === 'watch' }" @click="view = 'watch'">盯盘</button>
          <button :class="{ on: view === 'review' }" @click="view = 'review'">复盘</button>
          <button :class="{ on: view === 'screener' }" @click="view = 'screener'">选股</button>
          <button :class="{ on: view === 'valuation' }" @click="view = 'valuation'">估值</button>
          <button :class="{ on: view === 'fund' }" @click="view = 'fund'">基金</button>
          <button :class="{ on: view === 'detail' }" @click="view = 'detail'">详情</button>
        </div>
        <div class="meta mono">
          <span>{{ phaseLabel }}</span>
          <span class="sep">·</span>
          <span>{{ provider || '—' }}</span>
          <span class="sep">·</span>
          <span>{{ updatedAt }}</span>
          <span v-if="active" class="sep">·</span>
          <span v-if="active">{{ active.name }} {{ num(active.price) }}
            <span :class="trendClass(active.pct_chg)">{{ signPct(active.pct_chg) }}</span>
          </span>
        </div>
        <button class="ghost" @click="loadQuotes(true)">刷新</button>
      </div>

      <IndexBar :rows="indexes" />
      <SummaryCards :summary="summary" />
      <div v-if="error" class="banner">{{ error }}</div>
      <AlertBanner
        :rows="visibleAlerts"
        @remove="removeAlert"
        @dismiss="dismissAlert"
        @pick="onAlertPick"
      />
    </header>

    <main v-if="view === 'watch'">
      <WatchList
        class="col-left"
        :rows="watchRows"
        :active-key="active?.key || ''"
        @select="selectStock"
        @add="addWatch"
        @remove="removeWatch"
        @set-group="onWatchGroup"
      />

      <section class="col-center">
        <div class="chart-mode">
          <button :class="{ on: chartMode === 'daily' }" @click="chartMode = 'daily'">日K</button>
          <button :class="{ on: chartMode === 'intraday' }" @click="chartMode = 'intraday'">分时</button>
        </div>
        <IntradayChart
          v-if="chartMode === 'intraday'"
          :rows="intraday?.rows || []"
          :prev-close="intraday?.prev_close ?? null"
          :loading="loadingIntraday"
          :title="active ? `${active.name} ${active.code}` : '分时'"
        />
        <KLineChart
          v-else
          :rows="klineRows"
          :loading="loadingKline"
          :title="active ? `${active.name} ${active.code}` : 'K线'"
        />
        <MarketTable
          :rows="spotRows"
          :active-key="active?.key || ''"
          :sort="sort"
          :order="order"
          @select="selectStock"
          @sort-change="onSortChange"
          @need-finance="onNeedFinance"
        />
      </section>

      <div class="col-right panel-outer">
        <div class="tabs">
          <button
            v-for="t in TABS"
            :key="t.key"
            :class="{ on: rankTab === t.key }"
            @click="rankTab = t.key"
          >
            {{ t.label }}
          </button>
        </div>
        <RankList
          :title="activeTab?.label || ''"
          :rows="rankRows"
          :metric="activeTab?.metric || 'pct_chg'"
          :active-key="active?.key || ''"
          @select="selectStock"
        />
      </div>
    </main>

    <PortfolioView v-else-if="view === 'portfolio'" @pick="onFundPick" />

    <ReviewView
      v-else-if="view === 'review'"
      :rank-rows="rankData.flow || []"
      :phase="phase"
      @pick="onReviewPick"
    />

    <ScreenerView v-else-if="view === 'screener'" @pick="onReviewPick" />

    <ValuationView v-else-if="view === 'valuation'" />

    <FundView v-else-if="view === 'fund'" @pick="onFundPick" />

    <StockDetail v-else :stock="active" />
  </div>
</template>

<style scoped>
.app {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px 12px 12px;
}

header {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.top {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.2px;
}

.ver {
  font-size: 10px;
  color: var(--dim);
  border: 1px solid var(--border);
  border-radius: 3px;
  padding: 0 3px;
}

.view-tabs {
  display: flex;
  gap: 4px;
}

.view-tabs button {
  padding: 3px 14px;
  font-size: 12px;
  color: var(--muted);
}

.view-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--dim);
}

.dot.live {
  background: var(--up);
  box-shadow: 0 0 0 3px rgba(245, 69, 92, 0.18);
}

.meta {
  flex: 1;
  font-size: 11px;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 5px;
}

.sep {
  color: var(--dim);
}

main {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 268px minmax(0, 1fr) 232px;
  gap: 10px;
}

.col-left {
  min-height: 0;
}

.col-center {
  min-width: 0;
  min-height: 0;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) minmax(180px, 42%);
  gap: 8px;
}

.chart-mode {
  display: flex;
  gap: 4px;
}

.chart-mode button {
  padding: 3px 12px;
  font-size: 11px;
  color: var(--muted);
}

.chart-mode button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.col-right {
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tabs {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;
}

.tabs button {
  padding: 4px 0;
  font-size: 11px;
  color: var(--muted);
}

.tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.banner {
  padding: 6px 12px;
  border-radius: 6px;
  background: rgba(245, 69, 92, 0.1);
  border: 1px solid rgba(245, 69, 92, 0.3);
  color: #ff8a99;
  font-size: 12px;
}

@media (max-width: 1180px) {
  main {
    grid-template-columns: 220px minmax(0, 1fr);
  }
  .col-right {
    display: none;
  }
}
</style>
