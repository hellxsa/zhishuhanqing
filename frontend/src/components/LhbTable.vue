<script setup>
import { money, num, signPct, trendClass } from '../format'

defineProps({
  rows: { type: Array, default: () => [] },
  stats: { type: Object, default: () => ({}) },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['pick'])
</script>

<template>
  <div class="panel lhb">
    <div class="panel-head">
      <span>
        龙虎榜
        <span v-if="stats.stocks" class="meta mono">
          {{ stats.stocks }} 只 / {{ stats.records }} 次上榜 ·
          净买 {{ money(stats.net_buy_total) }}
        </span>
      </span>
      <span class="hint">{{ loading ? '加载中…' : '近 7 日 · 按净买入排序' }}</span>
    </div>

    <div class="panel-body">
      <table v-if="rows.length">
        <thead>
          <tr>
            <th style="width: 132px">名称</th>
            <th>上榜日</th>
            <th>涨跌幅</th>
            <th>净买额</th>
            <th>买入额</th>
            <th>卖出额</th>
            <th>次数</th>
            <th style="width: 210px">当日解读</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.code" @click="emit('pick', { code: r.code, name: r.name })">
            <td>
              <span class="nm">{{ r.name }}</span>
              <span class="cd mono">{{ r.code }}</span>
            </td>
            <td class="mono dim">{{ r.date }}</td>
            <td class="mono" :class="trendClass(r.pct_chg)">{{ signPct(r.pct_chg) }}</td>
            <td class="mono" :class="trendClass(r.net_buy)">{{ money(r.net_buy) }}</td>
            <td class="mono dim">{{ money(r.buy) }}</td>
            <td class="mono dim">{{ money(r.sell) }}</td>
            <td class="mono" :class="r.times > 1 ? 'up' : 'dim'">{{ r.times }}</td>
            <td class="comment">{{ r.comment || r.reason || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty">{{ loading ? '加载中…' : '近 7 日无龙虎榜数据' }}</div>
    </div>
  </div>
</template>

<style scoped>
.lhb {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.meta {
  margin-left: 8px;
  font-size: 11px;
  color: var(--muted);
  font-weight: 400;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
}

.nm {
  display: inline-block;
  max-width: 70px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}

.cd {
  margin-left: 5px;
  font-size: 10px;
  color: var(--dim);
}

.comment {
  text-align: left;
  color: var(--muted);
  max-width: 210px;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
