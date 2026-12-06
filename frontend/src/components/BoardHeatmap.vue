<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { money, signPct } from '../format'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['select'])

const el = ref(null)
let chart = null
let observer = null

const NEUTRAL = [42, 47, 58]
const UP = [245, 69, 92]
const DOWN = [23, 178, 106]

function lerp(a, b, t) {
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(',')})`
}

/** 涨跌幅映射到颜色，±5% 以上饱和；0 附近保持中性灰 */
function colorOf(pct) {
  const p = Number(pct) || 0
  const t = Math.min(Math.abs(p) / 5, 1)
  return p >= 0 ? lerp(NEUTRAL, UP, t * 0.92) : lerp(NEUTRAL, DOWN, t * 0.92)
}

/** 面积用 流入+流出 近似板块成交额 */
function weight(r) {
  const w = (Number(r.inflow) || 0) + (Number(r.outflow) || 0)
  return w > 0 ? w : Number(r.company_count) || 1
}

function buildOption(rows) {
  const data = rows.map((r) => ({
    name: r.name,
    value: weight(r),
    pct: r.pct_chg,
    net: r.net_inflow,
    leader: r.leader,
    leaderPct: r.leader_pct,
    count: r.company_count,
    itemStyle: { color: colorOf(r.pct_chg) },
  }))

  const total = data.reduce((sum, d) => sum + d.value, 0) || 1

  // treemap 会切出窄条，面积够大但形状窄的块放不下文字，会被截成残字。
  // 因此只给足够大的块打标签；另外强制标注涨跌幅最大/最小的那块，
  // 它们面积可能不大，却是最需要被看见的信息。
  const pcts = data.map((d) => Number(d.pct) || 0)
  const extreme = new Set([Math.max(...pcts), Math.min(...pcts)])

  const labelOf = (p) => {
    const share = p.data.value / total
    const pct = Number(p.data.pct) || 0
    const forced = extreme.has(pct) && share >= 0.006
    if (!forced && share < 0.012) return ''
    return `${p.name}\n${signPct(pct)}`
  }

  return {
    backgroundColor: 'transparent',
    animation: false,
    tooltip: {
      backgroundColor: '#171c27',
      borderColor: '#222834',
      textStyle: { color: '#dbe1ea', fontSize: 11 },
      formatter: (p) => {
        const d = p.data
        return [
          `<div style="font-weight:500;margin-bottom:3px">${d.name}</div>`,
          `<div>涨跌幅 ${signPct(d.pct)}</div>`,
          `<div>净额 ${money(d.net)}</div>`,
          `<div>家数 ${d.count ?? '—'}</div>`,
          `<div>领涨 ${d.leader ?? '—'} ${d.leaderPct != null ? signPct(d.leaderPct) : ''}</div>`,
        ].join('')
      },
    },
    series: [
      {
        type: 'treemap',
        roam: false,
        nodeClick: false,
        squareRatio: 1.4,
        breadcrumb: { show: false },
        width: '100%',
        height: '100%',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        itemStyle: { borderColor: '#0b0e14', borderWidth: 1, gapWidth: 1 },
        label: {
          show: true,
          color: '#fff',
          fontSize: 11,
          lineHeight: 15,
          overflow: 'truncate',
          formatter: labelOf,
        },
        upperLabel: { show: false },
        data,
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
  chart.on('click', (p) => {
    if (p?.data?.name) emit('select', p.data.name)
  })
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

watch(() => props.rows, render)

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="panel heat">
    <div class="panel-head">
      <span>板块热力图</span>
      <span class="hint">{{ loading ? '加载中…' : `${rows.length} 个板块 · 面积=资金规模` }}</span>
    </div>
    <div ref="el" class="chart"></div>
    <div v-if="!rows.length && !loading" class="empty">暂无板块数据</div>
  </div>
</template>

<style scoped>
.heat {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chart {
  flex: 1;
  min-height: 200px;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
}
</style>
