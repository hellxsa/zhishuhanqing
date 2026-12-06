<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { money, num, signPct, trendClass } from '../format'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  title: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})

const el = ref(null)
let chart = null
let observer = null

const UP = '#f5455c'
const DOWN = '#17b26a'
const AXIS = '#222834'
const TEXT = '#7b8496'

function movingAverage(values, window) {
  const out = []
  let sum = 0
  for (let i = 0; i < values.length; i += 1) {
    sum += values[i]
    if (i >= window) sum -= values[i - window]
    out.push(i >= window - 1 ? +(sum / window).toFixed(2) : null)
  }
  return out
}

function buildOption(rows) {
  const dates = rows.map((r) => r.date)
  const candles = rows.map((r) => [r.open, r.close, r.low, r.high])
  const closes = rows.map((r) => r.close)
  const volumes = rows.map((r, i) => ({
    value: r.volume,
    itemStyle: { color: r.close >= r.open ? UP : DOWN, opacity: 0.55 },
  }))

  return {
    backgroundColor: 'transparent',
    animation: false,
    legend: {
      data: ['MA5', 'MA10', 'MA20'],
      top: 2,
      right: 8,
      itemWidth: 10,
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
        const cls = trendClass(r.pct_chg ?? r.close - r.open)
        return [
          `<div style="font-size:11px;color:#7b8496;margin-bottom:3px">${r.date}</div>`,
          `<div>开 ${num(r.open)}　高 ${num(r.high)}</div>`,
          `<div>低 ${num(r.low)}　收 <b>${num(r.close)}</b></div>`,
          `<div>量 ${(r.volume / 1e4).toFixed(1)}万手　额 ${money(r.amount)}</div>`,
        ].join('')
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    grid: [
      { left: 8, right: 12, top: 26, height: '58%', containLabel: true },
      { left: 8, right: 12, top: '73%', height: '17%', containLabel: true },
    ],
    xAxis: [
      {
        type: 'category',
        data: dates,
        boundaryGap: true,
        axisLine: { lineStyle: { color: AXIS } },
        axisLabel: { color: TEXT, fontSize: 10 },
        axisTick: { show: false },
        splitLine: { show: false },
      },
      {
        type: 'category',
        gridIndex: 1,
        data: dates,
        boundaryGap: true,
        axisLine: { lineStyle: { color: AXIS } },
        axisLabel: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
      },
    ],
    yAxis: [
      {
        scale: true,
        position: 'right',
        axisLine: { show: false },
        axisLabel: { color: TEXT, fontSize: 10 },
        splitLine: { lineStyle: { color: 'rgba(34,40,52,0.7)' } },
      },
      {
        gridIndex: 1,
        scale: true,
        position: 'right',
        axisLine: { show: false },
        axisLabel: { show: false },
        splitLine: { show: false },
      },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 55, end: 100 },
      {
        type: 'slider',
        xAxisIndex: [0, 1],
        bottom: 0,
        height: 14,
        borderColor: AXIS,
        fillerColor: 'rgba(59,130,246,0.12)',
        handleStyle: { color: '#354052' },
        textStyle: { color: TEXT, fontSize: 9 },
        start: 55,
        end: 100,
      },
    ],
    series: [
      {
        name: 'K线',
        type: 'candlestick',
        data: candles,
        itemStyle: {
          color: UP,
          color0: DOWN,
          borderColor: UP,
          borderColor0: DOWN,
          borderWidth: 1,
        },
      },
      {
        name: 'MA5',
        type: 'line',
        data: movingAverage(closes, 5),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#e8b339' },
      },
      {
        name: 'MA10',
        type: 'line',
        data: movingAverage(closes, 10),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#3b82f6' },
      },
      {
        name: 'MA20',
        type: 'line',
        data: movingAverage(closes, 20),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#a855f7' },
      },
      {
        name: '成交量',
        type: 'bar',
        xAxisIndex: 1,
        yAxisIndex: 1,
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
  chart.setOption(buildOption(props.rows), true)
}

onMounted(() => {
  chart = echarts.init(el.value, null, { renderer: 'canvas' })
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

watch(() => props.rows, render, { deep: false })

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="kline panel">
    <div class="panel-head">
      <span>
        {{ title || 'K线' }}
        <span v-if="rows.length" class="last mono" :class="trendClass(rows.at(-1).close - rows.at(-2)?.close)">
          {{ num(rows.at(-1).close) }}
        </span>
      </span>
      <span v-if="loading" class="hint">加载中…</span>
      <span v-else-if="rows.length" class="hint">{{ rows.length }} 根 · 前复权</span>
    </div>
    <div ref="el" class="chart"></div>
    <div v-if="!rows.length && !loading" class="empty">选择左侧股票查看K线</div>
  </div>
</template>

<style scoped>
.kline {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chart {
  flex: 1;
  min-height: 240px;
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
