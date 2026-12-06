<script setup>
import { money, signPct, trendClass } from '../format'

defineProps({
  title: { type: String, default: '' },
  rows: { type: Array, default: () => [] },
  metric: { type: String, default: 'pct_chg' },
  activeKey: { type: String, default: '' },
})

const emit = defineEmits(['select'])

function value(r, metric) {
  return metric === 'pct_chg' ? signPct(r.pct_chg) : money(r[metric])
}
</script>

<template>
  <div class="panel rank">
    <div class="panel-head"><span>{{ title }}</span></div>
    <div class="panel-body">
      <div
        v-for="(r, i) in rows"
        :key="r.key"
        class="row"
        :class="{ active: r.key === activeKey }"
        @click="emit('select', r)"
      >
        <span class="idx mono">{{ i + 1 }}</span>
        <span class="nm">{{ r.name }}</span>
        <span class="val mono" :class="trendClass(r[metric])">{{ value(r, metric) }}</span>
      </div>
      <div v-if="!rows.length" class="empty">暂无数据</div>
    </div>
  </div>
</template>

<style scoped>
.rank {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-body {
  flex: 1;
  min-height: 0;
}

.row {
  display: grid;
  grid-template-columns: 18px 1fr auto;
  gap: 6px;
  align-items: center;
  padding: 5px 10px;
  cursor: pointer;
  border-bottom: 1px solid rgba(34, 40, 52, 0.5);
}

.row:hover {
  background: #1a202c;
}

.row.active {
  background: #1e2838;
  box-shadow: inset 2px 0 0 var(--accent);
}

.idx {
  color: var(--dim);
  font-size: 10px;
}

.nm {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
}

.val {
  font-size: 12px;
}
</style>
