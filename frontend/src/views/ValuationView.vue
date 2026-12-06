<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api, exportExcel } from '../api'
import { money, num, signPct, trendClass } from '../format'

const INDEXES = ['沪深300', '上证50', '中证500']
const ZONE_CLASS = { 低估: 'z-low', 偏低: 'z-low2', 合理: 'z-mid', 偏高: 'z-high2', 高估: 'z-high' }

/** 分位条按数值取色：分位本身就该是"贵不贵"的直观信号 */
function barColor(pct) {
  if (pct == null) return '#2a3140'
  if (pct < 20) return '#17b26a'
  if (pct < 40) return '#5ec98f'
  if (pct <= 60) return '#8b93a3'
  if (pct < 80) return '#e8b339'
  return '#f5455c'
}

const cards = ref([])
const active = ref('沪深300')
const series = ref([])
const industries = ref([])
const dist = ref(null)
const chartTab = ref('trend')
const replayDates = ref([])
const replayDate = ref('')   // '' = 今天（实时）；YYYY-MM-DD = 回放
const loading = ref(false)
const error = ref('')
const sortKey = ref('pe_median')
const sortAsc = ref(true)

const el = ref(null)
const el2 = ref(null)
let chart = null
let chart2 = null
let observer = null

const activeCard = computed(() => cards.value.find((c) => c.meta.index === active.value) || null)

const sortedIndustries = computed(() => {
  const rows = [...industries.value]
  const k = sortKey.value
  rows.sort((a, b) => {
    const av = a[k] ?? -Infinity
    const bv = b[k] ?? -Infinity
    return sortAsc.value ? av - bv : bv - av
  })
  return rows
})

function onSort(key) {
  if (sortKey.value === key) sortAsc.value = !sortAsc.value
  else {
    sortKey.value = key
    sortAsc.value = key === 'pe_median' || key === 'pb_median'
  }
}

const BUCKET_COLOR = {
  '亏损': '#55607a',
  '0-10': '#17b26a',
  '10-20': '#5ec98f',
  '20-30': '#8b93a3',
  '30-40': '#8b93a3',
  '40-50': '#e8b339',
  '50-70': '#d98b20',
  '70-100': '#e8630a',
  '100+': '#f5455c',
}

function renderDist() {
  if (!chart2 || !dist.value) return
  const labels = dist.value.buckets.map((b) => b.label)
  const colors = dist.value.buckets.map((b) => BUCKET_COLOR[b.label] || '#8b93a3')
  chart2.setOption({
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 50, right: 14, top: 24, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#171c27',
      borderColor: '#222834',
      textStyle: { color: '#dbe1ea', fontSize: 11 },
      formatter: (ps) => {
        const p = ps[0]
        const b = dist.value.buckets[p.dataIndex]
        return `${b.label}<br/>${b.count} 只 · ${b.pct}%`
      },
    },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#222834' } },
      axisLabel: { color: '#7b8496', fontSize: 10 },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      name: '家数',
      nameTextStyle: { color: '#7b8496', fontSize: 10 },
      axisLabel: { color: '#7b8496', fontSize: 10 },
      splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } },
    },
    series: [
      {
        type: 'bar',
        data: dist.value.buckets.map((b) => b.count),
        barMaxWidth: 46,
        itemStyle: { color: (p) => colors[p.dataIndex] },
        label: { show: true, position: 'top', color: '#7b8496', fontSize: 10 },
      },
    ],
  }, true)
}

function renderChart() {
  if (!chart || !activeCard.value) return
  const data = activeCard.value.series.map((p) => [p.date, p.pe])
  chart.setOption({
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 46, right: 14, top: 16, bottom: 24 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#171c27',
      borderColor: '#222834',
      textStyle: { color: '#dbe1ea', fontSize: 11 },
      formatter: (ps) => `${ps[0].axisValue}<br/>PE ${ps[0].data[1]}`,
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#222834' } },
      axisLabel: { color: '#7b8496', fontSize: 10 },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      scale: true,
      axisLabel: { color: '#7b8496', fontSize: 10 },
      splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } },
    },
    series: [
      {
        type: 'line',
        data,
        showSymbol: false,
        lineStyle: { width: 1.2, color: '#3b82f6' },
        areaStyle: { color: 'rgba(59,130,246,0.10)' },
      },
    ],
  }, true)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const results = await Promise.all(INDEXES.map((s) => api.valuationIndex(s)))
    cards.value = results
    const cur = results.find((r) => r.meta.index === active.value) || results[0]
    active.value = cur.meta.index
    series.value = cur.series
    renderChart()

    const ind = await api.valuationIndustry(8)
    industries.value = ind.rows
    try {
      replayDates.value = (await api.valuationDates()).dates
      await loadDist()
    } catch {
      // 分布数据失败不影响主流程
    }

/** 分布数据：实时或按历史快照回放 */
async function loadDist() {
  dist.value = await api.valuationDist(false, replayDate.value || undefined)
  if (chartTab.value === 'dist') renderDist()
}

watch(replayDate, () => {
  loadDist().catch(() => {})
})
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

watch(active, () => {
  const c = activeCard.value
  if (c) {
    series.value = c.series
    renderChart()
  }
})

watch(chartTab, (v) => {
  if (v === 'dist') renderDist()
  else renderChart()
})

onMounted(() => {
  chart = echarts.init(el.value, null, { renderer: 'canvas' })
  chart2 = echarts.init(el2.value, null, { renderer: 'canvas' })
  observer = new ResizeObserver(() => {
    chart && chart.resize()
    chart2 && chart2.resize()
  })
  observer.observe(el.value)
  observer.observe(el2.value)
  load()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
  chart2?.dispose()
  chart2 = null
})
</script>

<template>
  <div class="valuation">
    <div class="cards">
      <div
        v-for="c in cards"
        :key="c.meta.index"
        class="card"
        :class="{ on: active === c.meta.index }"
        @click="active = c.meta.index"
      >
        <div class="c-head">
          <span class="c-name">{{ c.meta.index }}</span>
          <span class="zone" :class="ZONE_CLASS[c.zone]">{{ c.zone }}</span>
        </div>
        <div class="c-pe mono">{{ num(c.current.pe_ttm) }}<span class="unit">PE</span></div>
        <div class="bar">
          <div
            v-for="(pct, k) in c.percentiles"
            :key="k"
            class="bar-row"
          >
            <span class="bar-label">{{ { all: '全历史', y10: '近10年', y5: '近5年' }[k] }}</span>
            <div class="bar-track">
              <div
                class="bar-fill"
                :style="{ width: (pct ?? 0) + '%', background: barColor(pct) }"
              ></div>
            </div>
            <span class="bar-val mono">{{ pct ?? '—' }}%</span>
          </div>
        </div>
        <div class="c-foot mono">{{ c.current.date }}</div>
      </div>
    </div>

    <div class="panel chart-panel">
      <div class="panel-head">
        <span>{{ chartTab === 'trend' ? `${active} · PE 月度走势` : '全市场 PE 分布' }}</span>
        <span v-if="chartTab === 'dist' && dist" class="hint">
          有效 {{ dist.stats.valid }} 只 · 中位 {{ dist.stats.median }} · 亏损 {{ dist.stats.loss_making }} 只
        </span>
        <span v-else class="hint">{{ series.length }} 期</span>
        <div class="chart-tabs">
          <button :class="{ on: chartTab === 'trend' }" @click="chartTab = 'trend'">走势</button>
          <button :class="{ on: chartTab === 'dist' }" @click="chartTab = 'dist'">分布</button>
          <select
            v-if="chartTab === 'dist'"
            v-model="replayDate"
            class="replay-select"
            :title="replayDate ? '回放 ' + replayDate : '实时'"
          >
            <option value="">今天（实时）</option>
            <option v-for="d in replayDates" :key="d" :value="d">回放 {{ d }}</option>
          </select>
        </div>
      </div>
      <div v-show="chartTab === 'trend'" ref="el" class="chart"></div>
      <div v-show="chartTab === 'dist'" ref="el2" class="chart"></div>
    </div>

    <div class="panel ind-panel">
      <div class="panel-head">
        <span>行业估值排行</span>
        <span class="hint">{{ industries.length }} 个行业 · 已剔除亏损</span>
        <button class="ghost" style="margin-left: auto" @click="exportExcel('industry')">导出</button>
      </div>
      <div class="panel-body">
        <table>
          <thead>
            <tr>
              <th style="width: 130px">行业</th>
              <th @click="onSort('count')">成分股 {{ sortKey === 'count' ? (sortAsc ? '↑' : '↓') : '' }}</th>
              <th @click="onSort('pe_median')">PE 中位 {{ sortKey === 'pe_median' ? (sortAsc ? '↑' : '↓') : '' }}</th>
              <th @click="onSort('pb_median')">PB 中位 {{ sortKey === 'pb_median' ? (sortAsc ? '↑' : '↓') : '' }}</th>
              <th @click="onSort('pct_chg_median')">今日中位涨幅 {{ sortKey === 'pct_chg_median' ? (sortAsc ? '↑' : '↓') : '' }}</th>
              <th>总市值</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in sortedIndustries" :key="r.industry">
              <td>{{ r.industry }}</td>
              <td class="mono dim">{{ r.count }}</td>
              <td class="mono">{{ num(r.pe_median) }}</td>
              <td class="mono">{{ num(r.pb_median) }}</td>
              <td class="mono" :class="trendClass(r.pct_chg_median)">{{ signPct(r.pct_chg_median) }}</td>
              <td class="mono dim">{{ money(r.total_mv) }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="!industries.length" class="empty">{{ loading ? '加载中…' : '暂无数据' }}</div>
      </div>
    </div>

    <div v-if="error" class="banner">{{ error }}</div>
  </div>
</template>

<style scoped>
.valuation {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-rows: auto minmax(140px, 1fr) minmax(150px, 1fr);
  gap: 10px;
  position: relative;
}

.cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
  transition: border-color 0.15s;
}

.card:hover {
  border-color: #354052;
}

.card.on {
  border-color: var(--accent);
  background: #131a26;
}

.c-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.c-name {
  font-size: 12px;
  color: var(--muted);
}

.zone {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  border: 1px solid var(--border);
}

.z-low { color: #17b26a; border-color: rgba(23, 178, 106, 0.5); }
.z-low2 { color: #5ec98f; border-color: rgba(94, 201, 143, 0.4); }
.z-mid { color: var(--muted); }
.z-high2 { color: #e8b339; border-color: rgba(232, 179, 57, 0.45); }
.z-high { color: var(--up); border-color: rgba(245, 69, 92, 0.5); }

.c-pe {
  font-size: 24px;
  font-weight: 500;
  margin: 4px 0 6px;
}

.unit {
  font-size: 10px;
  color: var(--dim);
  margin-left: 4px;
}

.bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.bar-row {
  display: grid;
  grid-template-columns: 42px 1fr 46px;
  align-items: center;
  gap: 6px;
}

.bar-label {
  font-size: 10px;
  color: var(--dim);
}

.bar-track {
  height: 5px;
  background: #1b2130;
  border-radius: 3px;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.2s;
}

.bar-val {
  font-size: 10px;
  color: var(--muted);
  text-align: right;
}

.c-foot {
  margin-top: 6px;
  font-size: 10px;
  color: var(--dim);
}

.chart-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chart-tabs {
  display: flex;
  gap: 3px;
}

.chart-tabs button {
  padding: 2px 9px;
  font-size: 11px;
  color: var(--muted);
}

.chart-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.replay-select {
  font-size: 11px;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 3px 6px;
  outline: none;
}

.chart {
  flex: 1;
  min-height: 0;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
}

.ind-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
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
</style>
