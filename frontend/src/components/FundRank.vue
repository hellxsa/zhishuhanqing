<script setup>
import { onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { num, signPct, trendClass } from '../format'
import { exportExcel } from '../api'

const emit = defineEmits(['pick'])

const TYPES = ['全部', '股票型', '混合型', '债券型', '指数型', 'QDII']
const SHARES = [
  { key: '全部', label: '全部' },
  { key: 'A', label: 'A 类' },
  { key: 'C', label: 'C 类' },
]
const COLS = [
  { k: 'daily', n: '日增长' },
  { k: 'm1', n: '近1月' },
  { k: 'm3', n: '近3月' },
  { k: 'y1', n: '近1年' },
  { k: 'ytd', n: '今年来' },
]

const type = ref('全部')
const share = ref('全部')
const keyword = ref('')
const sort = ref('y1')
const order = ref('desc')
const rows = ref([])
const meta = ref(null)
const loading = ref(false)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await api.fundRank({
      type: type.value,
      share: share.value,
      q: keyword.value,
      sort: sort.value,
      order: order.value,
      limit: 120,
    })
    rows.value = res.rows
    meta.value = res.meta
  } catch (e) {
    error.value = e.message
    rows.value = []
  } finally {
    loading.value = false
  }
}

function onSort(key) {
  if (sort.value === key) order.value = order.value === 'desc' ? 'asc' : 'desc'
  else {
    sort.value = key
    order.value = 'desc'
  }
  load()
}

function switchType(t) {
  if (type.value === t) return
  type.value = t
  load()
}

watch([share, keyword], load)

onMounted(load)
</script>

<template>
  <div class="rank">
    <div class="toolbar">
      <div class="group">
        <button
          v-for="t in TYPES"
          :key="t"
          :class="{ on: type === t }"
          @click="switchType(t)"
        >
          {{ t }}
        </button>
      </div>
      <span class="divider"></span>
      <div class="group">
        <button
          v-for="s in SHARES"
          :key="s.key"
          :class="{ on: share === s.key }"
          @click="share = s.key"
        >
          {{ s.label }}
        </button>
      </div>
      <input v-model="keyword" placeholder="代码或名称" spellcheck="false" />
      <span class="hint">
        {{ loading ? '加载中…' : `${meta?.matched ?? 0} / ${meta?.total ?? 0} 只` }}
      </span>
      <button class="ghost" @click="exportExcel('fund_rank', { type, share, q: keyword, sort, order })">导出</button>
    </div>

    <div class="panel table-panel">
      <div class="panel-body">
        <table v-if="rows.length">
          <thead>
            <tr>
              <th style="width: 210px">基金</th>
              <th @click="onSort('nav')">净值 {{ sort === 'nav' ? (order === 'desc' ? '↓' : '↑') : '' }}</th>
              <th
                v-for="c in COLS"
                :key="c.k"
                @click="onSort(c.k)"
              >
                {{ c.n }} {{ sort === c.k ? (order === 'desc' ? '↓' : '↑') : '' }}
              </th>
              <th>手续费</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.code" @click="emit('pick', r.code)">
              <td>
                <span class="nm">{{ r.name }}</span>
                <span class="cd mono">{{ r.code }}</span>
              </td>
              <td class="mono">{{ num(r.nav, 3) }}</td>
              <td
                v-for="c in COLS"
                :key="c.k"
                class="mono"
                :class="trendClass(r[c.k])"
              >
                {{ r[c.k] == null ? '—' : signPct(r[c.k]) }}
              </td>
              <td class="mono dim">{{ r.fee || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty">{{ loading ? '加载中…' : '没有匹配的基金' }}</div>
        <div v-if="error" class="err">{{ error }}</div>
      </div>
    </div>

    <div class="note">
      数据源不提供基金规模与经理信息，所以无法按「规模 &gt; 1 亿」「经理评分」筛选；
      可用维度为类型、份额类别（C 类申购费通常为 0）、阶段收益与关键词。
    </div>
  </div>
</template>

<style scoped>
.rank {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.group {
  display: flex;
  gap: 3px;
}

.group button {
  padding: 3px 9px;
  font-size: 11px;
  color: var(--muted);
}

.group button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.divider {
  width: 1px;
  height: 16px;
  background: var(--border);
}

.toolbar input {
  width: 120px;
  padding: 3px 7px;
  font-size: 11px;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  margin-left: auto;
}

.table-panel {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.nm {
  display: inline-block;
  max-width: 150px;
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

.dim {
  color: var(--muted);
}

.note {
  font-size: 10px;
  color: var(--dim);
  line-height: 1.6;
  padding: 0 2px;
}

.err {
  padding: 8px 12px;
  color: var(--up);
  font-size: 12px;
}
</style>
