<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import KLineChart from '../components/KLineChart.vue'
import FundNav from '../components/FundNav.vue'
import FundRank from '../components/FundRank.vue'
import { money, num, signPct, trendClass } from '../format'

const mode = ref('etf')
const fundCode = ref('')
const rows = ref([])
const keyword = ref('')
const active = ref(null)
const kline = ref([])
const loadingKline = ref(false)
const loading = ref(false)
const error = ref('')
const meta = ref(null)
const emit = defineEmits(['pick'])
const sort = ref('amount')
const order = ref('desc')
const etfTab = ref('kline')
const holdings = ref(null)
const loadingHoldings = ref(false)

const displayed = computed(() => rows.value.slice(0, 80))

async function loadList(force = false) {
  loading.value = true
  try {
    const res = await api.etf({ q: keyword.value, sort: sort.value, order: order.value, limit: 300, force })
    rows.value = res.rows
    meta.value = res.meta
    error.value = ''
  } catch (e) {
    error.value = e.message
    rows.value = []
  } finally {
    loading.value = false
  }
}

async function selectStock(row) {
  if (!row) return
  const changed = active.value?.code !== row.code
  active.value = row
  if (changed) holdings.value = null
  loadingKline.value = true
  try {
    const res = await api.etfKline(row.code, 250)
    kline.value = res.rows
  } catch (e) {
    error.value = e.message
    kline.value = []
  } finally {
    loadingKline.value = false
  }
}

async function loadHoldings() {
  if (holdings.value || !active.value) return
  loadingHoldings.value = true
  try {
    holdings.value = await api.etfHoldings(active.value.code)
  } catch (e) {
    error.value = e.message
  } finally {
    loadingHoldings.value = false
  }
}

watch(etfTab, (v) => {
  if (v === 'holdings') loadHoldings()
})

function openFund(code) {
  fundCode.value = code
  mode.value = 'fund'
}

function onSort(key) {
  if (sort.value === key) order.value = order.value === 'desc' ? 'asc' : 'desc'
  else {
    sort.value = key
    order.value = 'desc'
  }
  loadList()
}

let timer = null

onMounted(async () => {
  await loadList()
  const preferred = rows.value.find((r) => r.code === '510880') || rows.value[0]
  if (preferred) selectStock(preferred)
  timer = setInterval(() => loadList(), 30000)
})

watch(keyword, () => loadList())
</script>

<template>
  <div class="fund">
    <div class="mode-tabs">
      <button :class="{ on: mode === 'etf' }" @click="mode = 'etf'">场内 ETF</button>
      <button :class="{ on: mode === 'fund' }" @click="mode = 'fund'">场外基金</button>
      <button :class="{ on: mode === 'rank' }" @click="mode = 'rank'">基金排行</button>
    </div>

    <div v-if="mode === 'etf'" class="fund-body">
      <div class="panel list">
        <div class="panel-head">
          <span>ETF <span class="cnt">{{ meta?.matched ?? 0 }}</span></span>
          <input v-model="keyword" placeholder="代码或名称" spellcheck="false" />
        </div>
        <div class="panel-body">
          <table>
            <thead>
              <tr>
                <th>名称</th>
                <th @click="onSort('price')">最新 {{ sort === 'price' ? (order === 'desc' ? '↓' : '↑') : '' }}</th>
                <th @click="onSort('pct_chg')">涨跌 {{ sort === 'pct_chg' ? (order === 'desc' ? '↓' : '↑') : '' }}</th>
                <th @click="onSort('amount')">成交额 {{ sort === 'amount' ? (order === 'desc' ? '↓' : '↑') : '' }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="r in displayed"
                :key="r.code"
                :class="{ active: active?.code === r.code }"
                @click="selectStock(r)"
              >
                <td>
                  <div class="nm">{{ r.name }}</div>
                  <div class="cd mono">{{ r.code }}</div>
                </td>
                <td class="mono" :class="trendClass(r.pct_chg)">{{ num(r.price, 3) }}</td>
                <td class="mono" :class="trendClass(r.pct_chg)">{{ signPct(r.pct_chg) }}</td>
                <td class="mono dim">{{ money(r.amount) }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="!rows.length" class="empty">{{ loading ? '加载中…' : '没有匹配的 ETF' }}</div>
        </div>
      </div>

      <div class="right">
        <div class="panel brief" v-if="active">
          <div class="brief-main">
            <span class="b-name">{{ active.name }}</span>
            <span class="b-code mono">{{ active.code }}</span>
            <span class="b-price mono" :class="trendClass(active.pct_chg)">{{ num(active.price, 3) }}</span>
            <span class="b-pct mono" :class="trendClass(active.pct_chg)">{{ signPct(active.pct_chg) }}</span>
          </div>
          <div class="brief-sub mono">
            昨收 {{ num(active.prev_close, 3) }} · 今开 {{ num(active.open, 3) }} ·
            最高 {{ num(active.high, 3) }} · 最低 {{ num(active.low, 3) }} ·
            成交额 {{ money(active.amount) }}
          </div>
        </div>

        <div class="sub-tabs">
          <button :class="{ on: etfTab === 'kline' }" @click="etfTab = 'kline'">K线</button>
          <button :class="{ on: etfTab === 'holdings' }" @click="etfTab = 'holdings'">持仓</button>
          <span v-if="etfTab === 'holdings' && holdings" class="sub-hint">
            {{ holdings.summary.count }} 只 · 前十大 {{ holdings.summary.top10_weight }}%
          </span>
        </div>

        <KLineChart
          v-if="etfTab === 'kline'"
          :rows="kline"
          :loading="loadingKline"
          :title="active ? `${active.name} ${active.code}` : 'ETF K线'"
          class="chart"
        />

        <div v-else class="panel holdings">
          <div class="panel-body">
            <table v-if="holdings && holdings.rows.length">
              <thead>
                <tr>
                  <th>名称</th>
                  <th>权重</th>
                  <th>参考市值</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="h in holdings.rows"
                  :key="h.code"
                  class="pickable"
                  @click="emit('pick', { code: h.code, name: h.name })"
                >
                  <td>
                    <span class="nm">{{ h.name }}</span>
                    <span class="cd mono">{{ h.code }}</span>
                  </td>
                  <td class="mono up">{{ num(h.weight, 2) }}%</td>
                  <td class="mono dim">{{ money(h.market_value) }}</td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty">{{ loadingHoldings ? '加载持仓中…' : (holdings ? '无持仓数据' : '切换标的以加载') }}</div>
          </div>
          <div v-if="holdings" class="hold-note">
            市值按最小申赎单位折算，不代表基金真实规模；权重才有参考意义。
          </div>
        </div>
      </div>
    </div>

    <FundNav v-else-if="mode === 'fund'" :initial="fundCode" />

    <FundRank v-else @pick="openFund" />

    <div v-if="error" class="banner">{{ error }}</div>
  </div>
</template>

<style scoped>
.fund {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: relative;
}

.mode-tabs {
  display: flex;
  gap: 4px;
}

.mode-tabs button {
  padding: 3px 14px;
  font-size: 12px;
  color: var(--muted);
}

.mode-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.fund-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 10px;
}

.list {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.list input {
  width: 120px;
  padding: 3px 7px;
  font-size: 11px;
}

.cnt {
  color: var(--dim);
  font-size: 11px;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.nm {
  max-width: 172px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cd {
  font-size: 10px;
  color: var(--dim);
}

.dim {
  color: var(--muted);
}

.right {
  min-width: 0;
  min-height: 0;
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr);
  gap: 8px;
}

.brief {
  padding: 9px 13px;
}

.brief-main {
  display: flex;
  align-items: baseline;
  gap: 9px;
}

.b-name {
  font-size: 15px;
  font-weight: 500;
}

.b-code {
  font-size: 12px;
  color: var(--dim);
}

.b-price {
  font-size: 20px;
  font-weight: 500;
}

.b-pct {
  font-size: 12px;
}

.brief-sub {
  margin-top: 4px;
  font-size: 11px;
  color: var(--dim);
}

.chart {
  min-height: 0;
}

.sub-tabs {
  display: flex;
  align-items: center;
  gap: 4px;
}

.sub-tabs button {
  padding: 3px 12px;
  font-size: 11px;
  color: var(--muted);
}

.sub-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.sub-hint {
  font-size: 11px;
  color: var(--dim);
  margin-left: 6px;
}

.holdings {
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.pickable {
  cursor: pointer;
}

.pickable:hover {
  background: #1e2534;
}

.hold-note {
  padding: 6px 12px;
  border-top: 1px solid var(--border);
  font-size: 10px;
  color: var(--dim);
  line-height: 1.5;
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
  .fund-body {
    grid-template-columns: 280px minmax(0, 1fr);
  }
}
</style>
