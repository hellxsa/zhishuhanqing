<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api'
import { signPct, trendClass } from '../format'

/**
 * 回测弹层：把当前筛选条件跑一遍历史持有模拟。
 * 双曲线（组合 vs 沪深300）+ 汇总卡 + 个股明细。
 */
const props = defineProps({
  filters: { type: Array, default: () => [] },
  sort: { type: String, default: 'roe' },
})
const emit = defineEmits(['close'])

const holdDays = ref(30)
const running = ref(false)
const data = ref(null)
const error = ref('')

const chartEl = ref(null)
let chart = null
let observer = null

const exceedClass = computed(() => {
  const e = data.value?.summary?.excess
  return e == null ? '' : trendClass(e)
})

async function run() {
  running.value = true
  error.value = ''
  data.value = null
  try {
    data.value = await api.backtest({
      filters: props.filters,
      hold_days: Number(holdDays.value),
      top: 10,
      sort: props.sort,
    })
    setTimeout(renderChart, 60)
  } catch (e) {
    error.value = e.message
  } finally {
    running.value = false
  }
}

function renderChart() {
  if (!chartEl.value || !data.value) return
  if (!chart) chart = echarts.init(chartEl.value)
  const c = data.value.curves
  chart.setOption({
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 46, right: 14, top: 30, bottom: 24 },
    legend: {
      data: ['组合', '沪深300'],
      textStyle: { color: '#7b8496', fontSize: 10 },
      top: 0,
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#171c27',
      borderColor: '#222834',
      textStyle: { color: '#dbe1ea', fontSize: 11 },
      valueFormatter: (v) => signPct((v - 1) * 100),
    },
    xAxis: {
      type: 'category',
      data: c.dates.map((d) => d.slice(5)),
      axisLabel: { color: '#7b8496', fontSize: 10 },
      axisLine: { lineStyle: { color: '#222834' } },
    },
    yAxis: {
      type: 'value',
      scale: true,
      axisLabel: { color: '#7b8496', fontSize: 10, formatter: (v) => ((v - 1) * 100).toFixed(0) + '%' },
      splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } },
    },
    series: [
      {
        name: '组合',
        type: 'line',
        data: c.portfolio,
        showSymbol: false,
        lineStyle: { color: '#e8b339', width: 2 },
        itemStyle: { color: '#e8b339' },
      },
      {
        name: '沪深300',
        type: 'line',
        data: c.benchmark,
        showSymbol: false,
        lineStyle: { color: '#4d7fff', width: 1.5, type: 'dashed' },
        itemStyle: { color: '#4d7fff' },
      },
    ],
  }, true)
  chart.resize()
}

function onPick(e) {
  // 回测期间禁用交互；图表尺寸跟随弹层
  chart && chart.resize()
}

watch(holdDays, () => {
  // 档位变化自动重跑
  if (!running.value) run()
})

onMounted(() => {
  observer = new ResizeObserver(() => chart && chart.resize())
  if (chartEl.value) observer.observe(chartEl.value)
  run()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="cmp-mask" @click.self="!running && emit('close')">
    <div class="bt-panel">
      <div class="panel-head">
        <span>选股回测</span>
        <div class="hold-tabs">
          <button
            v-for="d in [10, 20, 30, 60]"
            :key="d"
            :class="{ on: holdDays === d }"
            :disabled="running"
            @click="holdDays = d"
          >
            {{ d }}天
          </button>
        </div>
        <button class="ghost" :disabled="running" @click="emit('close')">✕</button>
      </div>

      <div v-if="running" class="empty">回测中：拉取个股历史K线并计算…（约 5~10 秒）</div>
      <div v-else-if="error" class="empty err">{{ error }}</div>

      <template v-else-if="data">
        <div class="cards">
          <div class="card">
            <div class="k">组合收益</div>
            <div class="v mono" :class="trendClass(data.summary.portfolio_return)">
              {{ signPct(data.summary.portfolio_return) }}
            </div>
            <div class="s">{{ data.meta.stocks }} 只等权 · {{ data.meta.hold_days }} 天</div>
          </div>
          <div class="card">
            <div class="k">沪深300</div>
            <div class="v mono">{{ signPct(data.summary.benchmark_return ?? 0) }}</div>
            <div class="s">同区间基准</div>
          </div>
          <div class="card">
            <div class="k">超额收益</div>
            <div class="v mono" :class="exceedClass">{{ signPct(data.summary.excess ?? 0) }}</div>
            <div class="s">跑赢天数 {{ data.summary.win_days_pct ?? '—' }}%</div>
          </div>
          <div class="card">
            <div class="k">组内上涨占比</div>
            <div class="v mono">{{ data.summary.up_ratio ?? '—' }}%</div>
            <div class="s">{{ data.meta.start }} ~ {{ data.meta.end }}</div>
          </div>
        </div>

        <div ref="chartEl" class="chart"></div>

        <div class="panel-body">
          <table>
            <thead>
              <tr><th>股票</th><th>区间收益</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in data.rows" :key="r.code">
                <td><span class="nm">{{ r.name }}</span><span class="cd mono">{{ r.code }}</span></td>
                <td class="mono" :class="trendClass(r.return)">{{ signPct(r.return) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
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

.bt-panel {
  width: min(720px, 92vw);
  max-height: 86vh;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}

.hold-tabs {
  display: flex;
  gap: 3px;
  margin-left: auto;
}

.hold-tabs button {
  padding: 3px 10px;
  font-size: 11px;
  color: var(--muted);
}

.hold-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.hold-tabs button:disabled {
  opacity: 0.5;
}

.cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  padding: 10px 12px 0;
}

.card {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 10px;
}

.k {
  font-size: 10px;
  color: var(--muted);
  margin-bottom: 3px;
}

.v {
  font-size: 16px;
  font-weight: 500;
}

.s {
  font-size: 10px;
  color: var(--dim);
  margin-top: 2px;
}

.chart {
  height: 220px;
  flex: none;
  padding: 4px 6px;
}

.panel-body {
  overflow: auto;
  max-height: 24vh;
  padding: 0 12px 10px;
}

table {
  width: 100%;
}

td {
  padding: 5px 8px;
  font-size: 12px;
  border-bottom: 1px solid var(--border);
}

td:last-child {
  text-align: right;
}

.nm {
  margin-right: 6px;
}

.cd {
  font-size: 10px;
  color: var(--dim);
}

.empty {
  padding: 40px;
  text-align: center;
  color: var(--dim);
  font-size: 12px;
}

.empty.err {
  color: #ff8a99;
}
</style>
