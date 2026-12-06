<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { num, signPct } from '../format'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  prevClose: { type: Number, default: null },
  title: { type: String, default: '分时' },
  loading: { type: Boolean, default: false },
})

const el = ref(null)
let chart = null
let observer = null

const UP = '#f5455c'
const DOWN = '#17b26a'
const FLAT = '#8b93a3'
const AXIS = '#222834'
const TEXT = '#7b8496'
const AVG = '#e8b339'
const PRICE = '#3b82f6'

function buildOption(rows, prevClose) {
  const times = rows.map((r) => r.time)
  const prices = rows.map((r) => r.price)
  const avgs = rows.map((r) => r.avg_price)
  const volumes = rows.map((r, i) => ({
    value: r.volume,
    itemStyle: {
      color: prevClose
        ? (r.price >= prevClose ? UP : DOWN)
        : (i > 0 && r.price >= rows[i - 1].price ? UP : DOWN),
      opacity: 0.55,
    },
  }))

  // y 轴以昨收为中心对称，保证基准线居中、左右刻度对称
  let yMin, yMax
  if (prevClose) {
    const range =
      Math.max(...prices, prevClose) - Math.min(...prices, prevClose) ||
      prevClose * 0.005
    yMin = prevClose - range * 1.1
    yMax = prevClose + range * 1.1
  } else {
    const max = Math.max(...prices)
    const min = Math.min(...prices)
    const pad = (max - min) * 0.1 || max * 0.01
    yMin = min - pad
    yMax = max + pad
  }

  const grid = [
    { left: 8, right: 8, top: 24, height: '58%', containLabel: true },
    { left: 8, right: 8, top: '72%', height: '20%', containLabel: true },
  ]

  return {
    backgroundColor: 'transparent',
    animation: false,
    legend: {
      data: ['价格', '均价'],
      top: 2,
      right: 8,
      itemWidth: 12,
      itemHeight: 2,
      textStyle: { color: TEXT, fontSize: 10 },
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross', lineStyle: { color: '#354052' } },
      backgroundColor: '#171c27',
      borderColor: AXIS,
      textStyle: { color: '#dbe1ea', fontSize: 11 },
      formatter: (params) => {
        const idx = params[0]?.dataIndex
        if (idx == null) return ''
        const r = rows[idx]
        const chg = prevClose ? ((r.price - prevClose) / prevClose) * 100 : null
        const cls = chg == null ? '' : chg >= 0 ? 'up' : 'down'
        const color = chg == null ? '#dbe1ea' : chg >= 0 ? UP : DOWN
        return [
          `<div style="color:#7b8496;margin-bottom:3px">${r.time}</div>`,
          `<div>价格 <b style="color:${color}">${num(r.price)}</b> ${chg != null ? signPct(chg) : ''}</div>`,
          `<div>均价 ${num(r.avg_price)}</div>`,
          `<div>成交量 ${(r.volume / 10000).toFixed(1)}万股</div>`,
        ].join('')
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    grid,
    xAxis: [
      {
        type: 'category',
        data: times,
        boundaryGap: false,
        axisLine: { lineStyle: { color: AXIS } },
        axisLabel: { color: TEXT, fontSize: 10 },
        axisTick: { show: false },
        splitLine: { show: false },
      },
      {
        type: 'category',
        gridIndex: 1,
        data: times,
        axisLine: { lineStyle: { color: AXIS } },
        axisLabel: { show: false },
        axisTick: { show: false },
      },
    ],
    yAxis: [
      {
        min: yMin,
        max: yMax,
        position: 'left',
        axisLabel: {
          color: TEXT,
          fontSize: 10,
          formatter: (v) => v.toFixed(2),
        },
        splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } },
      },
      {
        // 右侧涨跌幅刻度，与左轴共用同一范围
        min: prevClose ? ((yMin - prevClose) / prevClose) * 100 : null,
        max: prevClose ? ((yMax - prevClose) / prevClose) * 100 : null,
        position: 'right',
        axisLabel: {
          color: TEXT,
          fontSize: 10,
          formatter: (v) => v.toFixed(1) + '%',
        },
        splitLine: { show: false },
      },
      {
        gridIndex: 1,
        position: 'right',
        axisLabel: { show: false },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '价格',
        type: 'line',
        data: prices,
        showSymbol: false,
        lineStyle: { width: 1.2, color: PRICE },
        areaStyle: { color: 'rgba(59,130,246,0.08)' },
        markLine: prevClose
          ? {
              silent: true,
              symbol: 'none',
              lineStyle: { color: '#55607a', type: 'dashed', width: 1 },
              label: { show: true, position: 'insideStartTop', color: TEXT, fontSize: 10, formatter: `昨收 ${num(prevClose)}` },
              data: [{ yAxis: prevClose }],
            }
          : undefined,
      },
      {
        name: '均价',
        type: 'line',
        data: avgs,
        showSymbol: false,
        lineStyle: { width: 1.2, color: AVG },
      },
      {
        name: '成交量',
        type: 'bar',
        xAxisIndex: 1,
        yAxisIndex: 2,
        data: volumes,
      },
    ],
  }
}

function render() {
  if (!chart) return
  if (!props.rows.length) {
    chart.clear()
    return
  }
  chart.setOption(buildOption(props.rows, props.prevClose), true)
}

onMounted(() => {
  chart = echarts.init(el.value, null, { renderer: 'canvas' })
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

watch(
  () => [props.rows, props.prevClose],
  () => render(),
  { deep: false }
)

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="intraday panel">
    <div class="panel-head">
      <span>
        {{ title }}
        <span v-if="rows.length" class="last mono" :class="prevClose ? (rows.at(-1).price >= prevClose ? 'up' : 'down') : ''">
          {{ num(rows.at(-1).price) }}
          <span v-if="prevClose">{{ signPct(((rows.at(-1).price - prevClose) / prevClose) * 100) }}</span>
        </span>
      </span>
      <span v-if="loading" class="hint">加载中…</span>
      <span v-else-if="rows.length" class="hint">当日分时 · 蓝线价格 · 黄线均价</span>
    </div>
    <div ref="el" class="chart"></div>
    <div v-if="!rows.length && !loading" class="empty">暂无分时数据</div>
  </div>
</template>

<style scoped>
.intraday {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chart {
  flex: 1;
  min-height: 200px;
  width: 100%;
}

.last {
  margin-left: 8px;
  font-size: 14px;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
}
</style>
