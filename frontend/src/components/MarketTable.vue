<script setup>
import { computed, ref, watch } from 'vue'
import { boardTag, money, num, signPct, trendClass } from '../format'
import { exportExcel } from '../api'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  activeKey: { type: String, default: '' },
  sort: { type: String, default: 'amount' },
  order: { type: String, default: 'desc' },
})

const emit = defineEmits(['select', 'sort-change', 'need-finance'])

const STORAGE_KEY = 'gupiao.market.columns'

const ALL_COLUMNS = [
  { key: 'price', label: '最新', kind: 'num', digits: 2 },
  { key: 'pct_chg', label: '涨跌幅', kind: 'pct' },
  { key: 'amount', label: '成交额', kind: 'money' },
  { key: 'turnover_rate', label: '换手', kind: 'pct1' },
  { key: 'volume_ratio', label: '量比', kind: 'num', digits: 2 },
  { key: 'main_net_inflow', label: '主力净额', kind: 'money' },
  { key: 'main_net_inflow_5d', label: '主力5日', kind: 'money' },
  { key: 'pct_chg_5d', label: '5日', kind: 'pct' },
  { key: 'pct_chg_20d', label: '20日', kind: 'pct' },
  { key: 'pct_chg_60d', label: '60日', kind: 'pct' },
  { key: 'pct_chg_ytd', label: '年初至今', kind: 'pct' },
  { key: 'amplitude', label: '振幅', kind: 'pct1' },
  { key: 'pe_ttm', label: 'PE', kind: 'num', digits: 1 },
  { key: 'pb', label: 'PB', kind: 'num', digits: 2 },
  { key: 'roe', label: 'ROE', kind: 'pct' },
  { key: 'total_mv', label: '总市值', kind: 'money' },
  { key: 'circ_mv', label: '流通市值', kind: 'money' },
  { key: 'industry', label: '行业', kind: 'text' },
]

// 需要财务数据（with_finance=true）才能展示的列
const FIN_KEYS = new Set(['roe', 'industry'])

const DEFAULT_KEYS = ['pct_chg', 'amount', 'turnover_rate', 'volume_ratio', 'main_net_inflow', 'pct_chg_5d', 'pct_chg_20d']

function loadSaved() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return [...DEFAULT_KEYS]
    const arr = JSON.parse(raw)
    if (!Array.isArray(arr) || !arr.length) return [...DEFAULT_KEYS]
    const valid = arr.filter((k) => ALL_COLUMNS.some((c) => c.key === k))
    return valid.length ? valid : [...DEFAULT_KEYS]
  } catch {
    return [...DEFAULT_KEYS]
  }
}

const selected = ref(loadSaved())
const showPanel = ref(false)

const columns = computed(() =>
  selected.value
    .map((k) => ALL_COLUMNS.find((c) => c.key === k))
    .filter(Boolean)
)

const dragKey = ref(null)

function onDragStart(key, e) {
  dragKey.value = key
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', key)
  }
}

/** 拖到目标列的位置：重排 selected，持久化由现有 watch 自动完成 */
function onDrop(targetKey) {
  if (!dragKey.value || dragKey.value === targetKey) return
  const arr = [...selected.value]
  const from = arr.indexOf(dragKey.value)
  const to = arr.indexOf(targetKey)
  if (from < 0 || to < 0) return
  arr.splice(from, 1)
  arr.splice(to, 0, dragKey.value)
  selected.value = arr
  dragKey.value = null
}

function toggleColumn(key) {
  const has = selected.value.includes(key)
  if (has && selected.value.length === 1) return // 至少保留一列
  selected.value = has
    ? selected.value.filter((k) => k !== key)
    : ALL_COLUMNS.filter((c) => [...selected.value, key].includes(c.key)).map((c) => c.key)
}

watch(selected, (keys) => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(keys))
  if (keys.some((k) => FIN_KEYS.has(k))) emit('need-finance')
}, { deep: true })

function onSort(col) {
  if (col.kind === 'text') return
  const next = props.sort === col.key && props.order === 'desc' ? 'asc' : 'desc'
  emit('sort-change', { sort: col.key, order: next })
}

function cell(r, col) {
  const v = r[col.key]
  if (v === null || v === undefined) return '—'
  if (col.kind === 'money') return money(v)
  if (col.kind === 'pct') return signPct(v)
  if (col.kind === 'pct1') return Number(v).toFixed(1) + '%'
  if (col.kind === 'text') return String(v)
  return num(v, col.digits ?? 2)
}

function cellClass(r, col) {
  if (col.kind === 'pct') return trendClass(r[col.key])
  if (col.kind === 'money' && col.key.startsWith('main_net_inflow')) return trendClass(r[col.key])
  return ''
}
</script>

<template>
  <div class="panel table-panel">
    <div class="toolbar">
      <button class="ghost col-btn" @click="showPanel = !showPanel">
        列 {{ columns.length }}/{{ ALL_COLUMNS.length }}
      </button>
      <button class="ghost col-btn" @click="exportExcel('spot', { sort, order })">导出</button>
      <div v-if="showPanel" class="col-panel">
        <label v-for="c in ALL_COLUMNS" :key="c.key" class="col-item">
          <input
            type="checkbox"
            :checked="selected.includes(c.key)"
            @change="toggleColumn(c.key)"
          />
          <span>{{ c.label }}</span>
        </label>
      </div>
    </div>

    <div class="panel-body" @click="showPanel = false">
      <table>
        <thead>
          <tr>
            <th style="width: 118px">名称</th>
            <th
              v-for="c in columns"
              :key="c.key"
              draggable="true"
              @dragstart="onDragStart(c.key, $event)"
              @dragover.prevent
              @drop="onDrop(c.key)"
              @dragend="dragKey = null"
              @click="onSort(c)"
            >
              {{ c.label }}
              <span v-if="sort === c.key" class="arrow">{{ order === 'desc' ? '↓' : '↑' }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in rows"
            :key="r.key"
            :class="{ active: r.key === activeKey }"
            @click="emit('select', r)"
          >
            <td>
              <span class="nm">{{ r.name }}</span>
              <span v-if="boardTag(r.board)" class="tag">{{ boardTag(r.board) }}</span>
              <span class="cd mono">{{ r.code }}</span>
            </td>
            <td v-for="c in columns" :key="c.key" class="mono" :class="cellClass(r, c)">
              {{ cell(r, c) }}
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="!rows.length" class="empty">暂无数据</div>
    </div>
  </div>
</template>

<style scoped>
.table-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  position: relative;
  /* 全局 .panel 是 overflow:hidden，会把列选择面板裁掉；
     滚动由 .panel-body 自己负责，这里放开不会漏内容 */
  overflow: visible;
}

.toolbar {
  position: absolute;
  top: 3px;
  right: 8px;
  z-index: 5;
}

.col-btn {
  font-size: 10px;
  padding: 2px 7px;
  color: var(--muted);
  background: var(--panel);
}

.col-panel {
  position: absolute;
  top: 26px;
  right: 0;
  width: 208px;
  max-height: 260px;
  overflow-y: auto;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2px 6px;
  padding: 8px 10px;
  background: var(--panel-2);
  border: 1px solid var(--border);
  border-radius: 8px;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.45);
}

.col-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--muted);
  cursor: pointer;
  padding: 2px 0;
}

.col-item input {
  width: 11px;
  height: 11px;
  accent-color: var(--accent);
}

.col-item:hover {
  color: var(--text);
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.nm {
  max-width: 62px;
  display: inline-block;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
}

.cd {
  margin-left: 5px;
  font-size: 10px;
  color: var(--dim);
}

.arrow {
  font-size: 10px;
  color: var(--accent);
}

th[draggable='true'] {
  cursor: grab;
}

th[draggable='true']:active {
  cursor: grabbing;
}
</style>
