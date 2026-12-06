<script setup>
import { computed } from 'vue'
import { money, trendClass } from '../format'

const props = defineProps({
  summary: { type: Object, default: null },
})

const ratio = computed(() => {
  const s = props.summary
  if (!s || !s.count) return 0
  return (s.up / s.count) * 100
})
</script>

<template>
  <div v-if="summary" class="cards">
    <div class="card">
      <div class="card-label">涨跌家数</div>
      <div class="card-value mono">
        <span class="up">{{ summary.up }}</span>
        <span class="sep">/</span>
        <span class="down">{{ summary.down }}</span>
        <span class="sep">/</span>
        <span class="flat">{{ summary.flat }}</span>
      </div>
      <div class="bar">
        <div class="bar-up" :style="{ width: ratio + '%' }"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-label">涨停 / 跌停</div>
      <div class="card-value mono">
        <span class="up">{{ summary.limit_up }}</span>
        <span class="sep">/</span>
        <span class="down">{{ summary.limit_down }}</span>
      </div>
      <div class="card-sub">中位涨幅 {{ summary.pct_median?.toFixed(2) }}%</div>
    </div>

    <div class="card">
      <div class="card-label">两市成交额</div>
      <div class="card-value mono">{{ money(summary.amount_total) }}</div>
      <div class="card-sub">共 {{ summary.count }} 只标的</div>
    </div>

    <div class="card">
      <div class="card-label">主力净流入</div>
      <div class="card-value mono" :class="trendClass(summary.main_net_inflow_total)">
        {{ money(summary.main_net_inflow_total) }}
      </div>
      <div class="card-sub">全市场合计</div>
    </div>
  </div>
</template>

<style scoped>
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

.card-label {
  font-size: 11px;
  color: var(--muted);
  margin-bottom: 5px;
}

.card-value {
  font-size: 18px;
  font-weight: 500;
}

.card-sub {
  font-size: 10px;
  color: var(--dim);
  margin-top: 3px;
}

.sep {
  color: var(--dim);
  font-size: 13px;
  margin: 0 2px;
}

.bar {
  height: 3px;
  margin-top: 7px;
  background: var(--down);
  border-radius: 2px;
  overflow: hidden;
}

.bar-up {
  height: 100%;
  background: var(--up);
}

@media (max-width: 900px) {
  .cards {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
