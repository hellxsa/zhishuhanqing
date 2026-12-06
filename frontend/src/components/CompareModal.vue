<script setup>
import { computed, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api'
import { money, num, signPct, trendClass } from '../format'

/**
 * 个股对比弹层：每行一个指标、每列一只股票，最优值高亮。
 * 数据来自 GET /api/compare（2~4 只）。
 */
const props = defineProps({
  codes: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'pick'])

const data = ref(null)
const loading = ref(false)
const error = ref('')

const ROWS = [
  { key: 'industry', label: '行业', type: 'text' },
  { key: 'price', label: '现价', type: 'num', digits: 3 },
  { key: 'pct_chg', label: '今日涨跌', type: 'pct' },
  { key: 'pct_chg_20d', label: '20日涨幅', type: 'pct', best: 'high' },
  { key: 'pct_chg_60d', label: '60日涨幅', type: 'pct', best: 'high' },
  { key: 'pe_ttm', label: 'PE(TTM)', type: 'num', best: 'neutral' },
  { key: 'pb', label: 'PB', type: 'num', best: 'neutral' },
  { key: 'total_mv', label: '总市值', type: 'money' },
  { key: 'roe', label: 'ROE', type: 'pct', best: 'high' },
  { key: 'gross_margin', label: '毛利率', type: 'pct', best: 'high' },
  { key: 'revenue_yoy', label: '营收同比', type: 'pct', best: 'high' },
  { key: 'net_profit_yoy', label: '净利同比', type: 'pct', best: 'high' },
]

const charts = ref(null)

async function load() {
  if (!props.codes?.length) return
  loading.value = true
  error.value = ''
  try {
    data.value = await api.compare(props.codes.join(','))
  } catch (e) {
    error.value = e.message
    data.value = null
  } finally {
    loading.value = false
  }
}

watch(() => props.codes, load, { immediate: true })

/** 最优列索引：best=high 取最大（PE/pb 中性不高亮） */
function bestIndex(row) {
  if (row.best !== 'high') return -1
  const vals = data.value?.rows?.map((r) => r[row.key]) || []
  let bi = -1
  let bv = -Infinity
  vals.forEach((v, i) => {
    if (typeof v === 'number' && v > bv) {
      bv = v
      bi = i
    }
  })
  return bi
}

function cellText(row, r) {
  const v = r[row.key]
  if (v == null) return '—'
  if (row.type === 'text') return v
  if (row.type === 'pct') return signPct(v)
  if (row.type === 'money') return money(v)
  return num(v, row.digits ?? 2)
}

function cellClass(row, r) {
  const v = r[row.key]
  if (v == null) return ''
  if (row.type === 'pct' && row.key !== 'pe_ttm' && row.key !== 'pb') return trendClass(v)
  return ''
}

const chartEl = ref(null)
let chart = null

const CHART_METRICS = [
  { key: 'roe', label: 'ROE %' },
  { key: 'pct_chg_20d', label: '20日涨幅 %' },
  { key: 'pe_ttm', label: 'PE(TTM)' },
]

function renderCharts() {
  if (!chartEl.value || !data.value) return
  if (!chart) chart = echarts.init(chartEl.value)
  const names = data.value.rows.map((r) => r.name)
  const series = CHART_METRICS.map((m, i) => ({
    name: m.label,
    type: 'bar',
    data: data.value.rows.map((r) => r[m.key] ?? 0),
    barMaxWidth: 22,
  }))
  chart.setOption({
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 44, right: 12, top: 30, bottom: 24 },
    legend: { textStyle: { color: '#7b8496', fontSize: 10 }, top: 0 },
    tooltip: { trigger: 'axis', backgroundColor: '#171c27', borderColor: '#222834', textStyle: { color: '#dbe1ea', fontSize: 11 } },
    xAxis: { type: 'category', data: names, axisLabel: { color: '#7b8496', fontSize: 10 }, axisLine: { lineStyle: { color: '#222834' } } },
    yAxis: { type: 'value', axisLabel: { color: '#7b8496', fontSize: 10 }, splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } } },
    series,
  }, true)
  chart.resize()
}

watch(data, () => setTimeout(renderCharts, 50))
</script>

<template>
  <div class="cmp-mask" @click.self="emit('close')">
    <div class="cmp-panel">
      <div class="panel-head">
        <span>个股对比</span>
        <button class="ghost" @click="emit('close')">✕</button>
      </div>

      <div v-if="loading" class="empty">加载对比数据…</div>
      <div v-else-if="error" class="empty err">{{ error }}</div>

      <template v-else-if="data">
        <div class="panel-body">
          <table>
            <thead>
              <tr>
                <th style="width: 90px">指标</th>
                <th v-for="r in data.rows" :key="r.code">{{ r.name }}<div class="code mono">{{ r.code }}</div></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in ROWS" :key="row.key">
                <td class="lbl">{{ row.label }}</td>
                <td
                  v-for="(r, i) in data.rows"
                  :key="r.code"
                  class="mono"
                  :class="[cellClass(row, r), { best: bestIndex(row) === i }]"
                >
                  {{ cellText(row, r) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div ref="chartEl" class="chart"></div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.cmp-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}

.cmp-panel {
  width: min(760px, 92vw);
  max-height: 86vh;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}

.panel-body {
  overflow: auto;
  max-height: 46vh;
}

table {
  width: 100%;
}

th,
td {
  padding: 6px 10px;
  text-align: right;
  font-size: 12px;
  border-bottom: 1px solid var(--border);
}

th:first-child,
td.lbl {
  text-align: left;
  color: var(--muted);
  font-size: 11px;
}

td.best {
  color: #ff8a99;
  font-weight: 500;
  background: rgba(245, 69, 92, 0.07);
}

.code {
  font-size: 10px;
  color: var(--dim);
  font-weight: 400;
}

.chart {
  height: 200px;
  flex: none;
}

.empty {
  padding: 32px;
  text-align: center;
  color: var(--dim);
  font-size: 12px;
}

.empty.err {
  color: #ff8a99;
}
</style>
