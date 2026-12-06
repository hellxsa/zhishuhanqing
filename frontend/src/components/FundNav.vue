<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api'
import { num, signPct, trendClass } from '../format'

const props = defineProps({
  initial: { type: String, default: '' },
})

const HOLDINGS = [
  { code: '002563', name: '泓德泓汇' },
  { code: '006373', name: '国富QDII' },
  { code: '000936', name: '博时产业' },
  { code: '000457', name: '摩根核心成长' },
]

const code = ref('002563')
const data = ref(null)
const loading = ref(false)
const error = ref('')

const el = ref(null)
let chart = null
let observer = null

function renderChart() {
  if (!chart || !data.value) return
  const rows = data.value.series
  chart.setOption({
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 52, right: 16, top: 18, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#171c27',
      borderColor: '#222834',
      textStyle: { color: '#dbe1ea', fontSize: 11 },
    },
    xAxis: {
      type: 'category',
      data: rows.map((r) => r.date),
      axisLine: { lineStyle: { color: '#222834' } },
      axisLabel: { color: '#7b8496', fontSize: 10 },
      axisTick: { show: false },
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
        data: rows.map((r) => r.nav),
        showSymbol: false,
        lineStyle: { width: 1.3, color: '#3b82f6' },
        areaStyle: { color: 'rgba(59,130,246,0.10)' },
      },
    ],
  }, true)
}

async function load() {
  if (!code.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await api.fund(code.value, 500)
    renderChart()
  } catch (e) {
    error.value = e.message
    data.value = null
    chart?.clear()
  } finally {
    loading.value = false
  }
}

function pick(item) {
  code.value = item.code
  load()
}

onMounted(() => {
  chart = echarts.init(el.value, null, { renderer: 'canvas' })
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
  if (props.initial) code.value = props.initial
  load()
})

/** 从排行榜跳转过来时切换标的 */
watch(() => props.initial, (v) => {
  if (v && v !== code.value) {
    code.value = v
    load()
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="fund-nav">
    <div class="toolbar">
      <input
        v-model="code"
        placeholder="基金代码"
        spellcheck="false"
        @keyup.enter="load"
      />
      <button @click="load">查询</button>
      <span class="divider"></span>
      <button
        v-for="h in HOLDINGS"
        :key="h.code"
        :class="{ on: code === h.code }"
        @click="pick(h)"
      >
        {{ h.name }}
      </button>
    </div>

    <div v-if="data" class="cards">
      <div class="card">
        <div class="k">最新净值</div>
        <div class="v mono" :class="trendClass(data.latest.daily_chg)">
          {{ num(data.latest.nav, 4) }}
        </div>
        <div class="s mono">{{ data.latest.date }}</div>
      </div>
      <div class="card">
        <div class="k">近 1 月</div>
        <div class="v mono" :class="trendClass(data.stages['1m'])">{{ signPct(data.stages['1m']) }}</div>
        <div class="s">近 1 周 {{ signPct(data.stages['1w']) }}</div>
      </div>
      <div class="card">
        <div class="k">近 1 年</div>
        <div class="v mono" :class="trendClass(data.stages['1y'])">{{ signPct(data.stages['1y']) }}</div>
        <div class="s">今年 {{ signPct(data.stages.ytd) }}</div>
      </div>
      <div class="card">
        <div class="k">最大回撤</div>
        <div class="v mono risk">{{ num(data.metrics.max_drawdown) }}%</div>
        <div class="s">历史峰值至今最大跌幅</div>
      </div>
      <div class="card">
        <div class="k">年化波动</div>
        <div class="v mono risk">{{ num(data.metrics.volatility) }}%</div>
        <div class="s">年化收益 {{ num(data.metrics.annual_return) }}%</div>
      </div>
      <div class="card">
        <div class="k">夏普比率</div>
        <div class="v mono">{{ num(data.metrics.sharpe) }}</div>
        <div class="s">无风险利率 2%</div>
      </div>
    </div>

    <div class="panel chart-panel">
      <div class="panel-head">
        <span>
          净值走势
          <span v-if="data" class="hint">{{ data.series.length }} 个净值点</span>
        </span>
        <span v-if="loading" class="hint">加载中…</span>
      </div>
      <div ref="el" class="chart"></div>
      <div v-if="!data && !loading" class="empty">输入基金代码查询</div>
    </div>

    <div v-if="error" class="banner">{{ error }}</div>
  </div>
</template>

<style scoped>
.fund-nav {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr);
  gap: 10px;
  position: relative;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.toolbar input {
  width: 108px;
}

.toolbar button.on {
  border-color: var(--accent);
  background: #16233a;
}

.divider {
  width: 1px;
  height: 16px;
  background: var(--border);
  margin: 0 3px;
}

.cards {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 10px;
}

.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 9px 11px;
}

.k {
  font-size: 10px;
  color: var(--muted);
  margin-bottom: 4px;
}

.v {
  font-size: 17px;
  font-weight: 500;
}

.v.risk {
  color: var(--warn);
}

.s {
  font-size: 10px;
  color: var(--dim);
  margin-top: 3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chart-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chart {
  flex: 1;
  min-height: 160px;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
  margin-left: 6px;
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
    grid-template-columns: repeat(3, 1fr);
  }
}
</style>
