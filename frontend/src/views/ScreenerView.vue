<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import { money, num, signPct, trendClass } from '../format'
import CompareModal from '../components/CompareModal.vue'
import BacktestModal from '../components/BacktestModal.vue'

const emit = defineEmits(['pick'])

// ---- 个股对比 ----
const picked = ref([])
const showBacktest = ref(false)

/** 当前筛选条件的可回测快照（与 run 的 payload 同构） */
const currentFilters = computed(() =>
  filters.value.map((f) => ({
    field: f.field,
    op: f.op,
    value: f.op === 'between'
      ? [Number(f.value?.[0] ?? f.value), Number(f.value?.[1] ?? f.value)]
      : Number(f.value),
  })),
)
const showCompare = ref(false)

function togglePick(code) {
  const i = picked.value.indexOf(code)
  if (i >= 0) picked.value.splice(i, 1)
  else if (picked.value.length < 4) picked.value.push(code)
}

const fields = ref([])
const filters = ref([])
const rows = ref([])
const meta = ref(null)
const loading = ref(false)
const error = ref('')

const OPS = [
  { value: 'gte', label: '≥' },
  { value: 'lte', label: '≤' },
  { value: 'gt', label: '>' },
  { value: 'lt', label: '<' },
  { value: 'between', label: '区间' },
]

/** 预设策略：直接对应常见选股思路 */
const PRESETS = [
  {
    name: '低估值高ROE',
    filters: [
      { field: 'roe', op: 'gte', value: 15 },
      { field: 'pe_ttm', op: 'between', value: [0, 30] },
    ],
    sort: 'roe',
  },
  {
    name: '高成长',
    filters: [
      { field: 'net_profit_yoy', op: 'gte', value: 50 },
      { field: 'revenue_yoy', op: 'gte', value: 20 },
      { field: 'gross_margin', op: 'gte', value: 30 },
    ],
    sort: 'net_profit_yoy',
  },
  {
    name: '尾盘买入',
    filters: [
      { field: 'pct_chg', op: 'between', value: [2, 5] },
      { field: 'avg_premium', op: 'gte', value: 0 },
      { field: 'turnover_rate', op: 'between', value: [3, 10] },
      { field: 'volume_ratio', op: 'gte', value: 1 },
      { field: 'main_net_inflow', op: 'gte', value: 0 },
    ],
    sort: 'main_net_inflow',
  },
  {
    name: '强势动量',
    filters: [
      { field: 'pct_chg_20d', op: 'gte', value: 10 },
      { field: 'turnover_rate', op: 'between', value: [3, 20] },
      { field: 'amount', op: 'gte', value: 300000000 },
    ],
    sort: 'pct_chg_20d',
  },
  {
    name: '小市值活跃',
    filters: [
      { field: 'circ_mv', op: 'between', value: [2000000000, 10000000000] },
      { field: 'volume_ratio', op: 'gte', value: 1.5 },
    ],
    sort: 'amount',
  },
]

const fieldMap = computed(() => Object.fromEntries(fields.value.map((f) => [f.name, f])))
const grouped = computed(() => {
  const out = {}
  fields.value.forEach((f) => {
    ;(out[f.group] ||= []).push(f)
  })
  return out
})

function addFilter(preset) {
  filters.value.push(preset || { field: 'roe', op: 'gte', value: 10 })
}

function removeFilter(i) {
  filters.value.splice(i, 1)
}

function unitOf(name) {
  return fieldMap.value[name]?.unit || ''
}

async function run(preset) {
  loading.value = true
  error.value = ''
  const payload = {
    filters: (preset?.filters || filters.value).map((f) => ({
      field: f.field,
      op: f.op,
      value: f.op === 'between'
        ? [Number(f.value?.[0] ?? f.value), Number(f.value?.[1] ?? f.value)]
        : Number(f.value),
    })),
    sort: preset?.sort || filters.value[0]?.field || 'roe',
    order: 'desc',
    limit: 50,
  }
  try {
    const res = await api.screen(payload)
    rows.value = res.rows
    meta.value = res.meta
    if (preset) filters.value = preset.filters.map((f) => ({ ...f, value: f.value }))
  } catch (e) {
    error.value = e.message
    rows.value = []
  } finally {
    loading.value = false
  }
}

function fmt(row, name) {
  const v = row[name]
  if (v == null) return '—'
  const f = fieldMap.value[name]
  if (f?.unit === '元') return money(v)
  if (f?.unit === '%') return signPct(v).replace('%', '')
  return num(v, 2)
}

onMounted(async () => {
  try {
    const res = await api.screenFields()
    fields.value = res.fields
    filters.value = PRESETS[0].filters.map((f) => ({ ...f, value: f.value }))
    run()
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <div class="screener">
    <div class="panel builder">
      <div class="panel-head">
        <span>条件选股</span>
        <span class="hint" v-if="meta">
          {{ meta.matched }} / {{ meta.universe }} 只 · 报告期 {{ meta.period }}
        </span>
      </div>

      <div class="presets">
        <span class="plabel">预设</span>
        <button v-for="p in PRESETS" :key="p.name" @click="run(p)">{{ p.name }}</button>
      </div>

      <div class="rows">
        <div v-for="(f, i) in filters" :key="i" class="frow">
          <select v-model="f.field">
            <optgroup v-for="(list, g) in grouped" :key="g" :label="g">
              <option v-for="opt in list" :key="opt.name" :value="opt.name">{{ opt.label }}</option>
            </optgroup>
          </select>
          <select v-model="f.op" class="op">
            <option v-for="o in OPS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
          <template v-if="f.op === 'between'">
            <input :value="f.value?.[0]" type="number" @input="f.value = [+$event.target.value, f.value?.[1]]" />
            <span class="dash">~</span>
            <input :value="f.value?.[1]" type="number" @input="f.value = [f.value?.[0], +$event.target.value]" />
          </template>
          <input v-else v-model.number="f.value" type="number" />
          <span class="unit">{{ unitOf(f.field) }}</span>
          <button class="del" @click="removeFilter(i)">×</button>
        </div>

        <div class="actions">
          <button class="ghost" @click="addFilter()">＋ 添加条件</button>
          <button class="primary" :disabled="loading" @click="run()">
            {{ loading ? '筛选中…' : '执行筛选' }}
          </button>
        </div>
      </div>
    </div>

    <div class="panel result">
      <div class="panel-body">
        <table v-if="rows.length">
          <thead>
            <tr>
              <th style="width: 40px" title="勾选 2~4 只对比">比</th>
              <th style="width: 112px">名称</th>
              <th>行业</th>
              <th>最新价</th>
              <th>涨幅</th>
              <th title="现价相对全天成交均价的偏离，>0 表示全天买盘占优">均价溢价</th>
              <th>ROE</th>
              <th>PE</th>
              <th>净利同比</th>
              <th>营收同比</th>
              <th>毛利率</th>
              <th>成交额</th>
              <th>总市值</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.key" @click="emit('pick', r)">
              <td @click.stop>
                <input
                  type="checkbox"
                  :checked="picked.includes(r.code)"
                  @change="togglePick(r.code)"
                />
              </td>
              <td>
                <span class="nm">{{ r.name }}</span>
                <span class="cd mono">{{ r.code }}</span>
              </td>
              <td class="ind">{{ r.industry || '—' }}</td>
              <td class="mono">{{ num(r.price) }}</td>
              <td class="mono" :class="trendClass(r.pct_chg)">{{ signPct(r.pct_chg) }}</td>
              <td class="mono" :class="trendClass(r.avg_premium)">{{ fmt(r, 'avg_premium') }}</td>
              <td class="mono up">{{ fmt(r, 'roe') }}</td>
              <td class="mono">{{ fmt(r, 'pe_ttm') }}</td>
              <td class="mono" :class="trendClass(r.net_profit_yoy)">{{ fmt(r, 'net_profit_yoy') }}</td>
              <td class="mono" :class="trendClass(r.revenue_yoy)">{{ fmt(r, 'revenue_yoy') }}</td>
              <td class="mono">{{ fmt(r, 'gross_margin') }}</td>
              <td class="mono">{{ money(r.amount) }}</td>
              <td class="mono">{{ money(r.total_mv) }}</td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty">{{ loading ? '筛选中…' : '没有符合条件的股票' }}</div>
        <div v-if="error" class="err">{{ error }}</div>
      </div>
    </div>
    <button class="cmp-fab bt-fab" @click="showBacktest = true">回测</button>

    <button
      v-if="picked.length"
      class="cmp-fab"
      :disabled="picked.length < 2"
      @click="showCompare = true"
    >
      对比 {{ picked.length }} 只
    </button>

    <BacktestModal
      v-if="showBacktest"
      :filters="currentFilters"
      :sort="filters.value?.[0]?.field || 'roe'"
      @close="showBacktest = false"
    />

    <CompareModal
      v-if="showCompare && picked.length >= 2"
      :codes="picked"
      @close="showCompare = false"
    />
  </div>
</template>

<style scoped>
.screener {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 10px;
}

.builder {
  display: flex;
  flex-direction: column;
}

.hint {
  font-size: 11px;
  color: var(--dim);
  font-weight: 400;
}

.presets {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border);
}

.plabel {
  font-size: 11px;
  color: var(--dim);
}

.rows {
  padding: 10px 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.frow {
  display: flex;
  align-items: center;
  gap: 6px;
}

select,
input {
  font-family: inherit;
  font-size: 12px;
  color: var(--text);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 7px;
  outline: none;
}

select:focus,
input:focus {
  border-color: var(--accent);
}

input {
  width: 92px;
}

.op {
  width: 64px;
}

.dash {
  color: var(--dim);
}

.unit {
  font-size: 11px;
  color: var(--dim);
  width: 18px;
}

.del {
  padding: 2px 8px;
  color: var(--dim);
}

.del:hover {
  color: var(--up);
}

.actions {
  display: flex;
  gap: 8px;
  margin-top: 2px;
}

.primary {
  border-color: var(--accent);
  background: #16233a;
  color: var(--text);
}

.primary:disabled {
  opacity: 0.5;
  cursor: default;
}

.result {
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
  max-width: 72px;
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

.ind {
  color: var(--muted);
  max-width: 92px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.err {
  padding: 8px 12px;
  color: var(--up);
  font-size: 12px;
}
.cmp-fab {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 60;
  padding: 9px 20px;
  font-size: 13px;
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 999px;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.4);
}

.cmp-fab:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.bt-fab {
  right: 118px;
  background: #2b6cb0;
}
</style>
