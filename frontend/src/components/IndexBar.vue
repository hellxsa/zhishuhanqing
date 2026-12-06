<script setup>
import { money, num, signPct, trendClass } from '../format'

defineProps({
  rows: { type: Array, default: () => [] },
})
</script>

<template>
  <div class="index-bar">
    <div v-for="r in rows" :key="r.code" class="index-item">
      <div class="idx-name">{{ r.name }}</div>
      <div class="idx-price mono" :class="trendClass(r.pct_chg)">{{ num(r.price, 2) }}</div>
      <div class="idx-pct mono" :class="trendClass(r.pct_chg)">{{ signPct(r.pct_chg) }}</div>
      <div class="idx-amount mono">{{ money(r.amount) }}</div>
    </div>
  </div>
</template>

<style scoped>
.index-bar {
  display: flex;
  gap: 1px;
  background: var(--border);
  border: 1px solid var(--border);
  border-radius: 10px;
  overflow: hidden;
}

.index-item {
  flex: 1;
  min-width: 0;
  background: var(--panel);
  padding: 8px 12px;
  display: grid;
  grid-template-columns: 1fr auto;
  grid-template-areas:
    'name name'
    'price pct'
    'amt amt';
  gap: 2px 8px;
}

.idx-name {
  grid-area: name;
  font-size: 11px;
  color: var(--muted);
}

.idx-price {
  grid-area: price;
  font-size: 16px;
  font-weight: 500;
}

.idx-pct {
  grid-area: pct;
  font-size: 12px;
  align-self: end;
  text-align: right;
}

.idx-amount {
  grid-area: amt;
  font-size: 10px;
  color: var(--dim);
}

@media (max-width: 900px) {
  .index-bar {
    flex-wrap: wrap;
  }
  .index-item {
    flex: 1 1 30%;
  }
}
</style>
