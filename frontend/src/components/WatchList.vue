<script setup>
import { computed, ref } from 'vue'
import { money, num, signPct, trendClass } from '../format'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  activeKey: { type: String, default: '' },
})

const emit = defineEmits(['select', 'add', 'remove', 'setGroup'])

const GROUPS = ['红利池', '动量池', '观察池']

const input = ref('')
const addGroup = ref('观察池')
const activeTab = ref('全部')
const error = ref('')

const visible = computed(() =>
  activeTab.value === '全部' ? props.rows : props.rows.filter((r) => r.grp === activeTab.value),
)

const groupCount = computed(() => {
  const m = { 全部: props.rows.length }
  for (const g of GROUPS) m[g] = props.rows.filter((r) => r.grp === g).length
  return m
})

function submit() {
  const code = input.value.trim()
  if (!code) return
  error.value = ''
  emit('add', { code, group: addGroup.value })
  input.value = ''
}
</script>

<template>
  <div class="panel watch">
    <div class="panel-head">
      <span>自选股 <span class="count">{{ rows.length }}</span></span>
      <form class="add-form" @submit.prevent="submit">
        <input v-model="input" placeholder="代码，如 600519" spellcheck="false" />
        <select v-model="addGroup" class="grp-select">
          <option v-for="g in GROUPS" :key="g" :value="g">{{ g }}</option>
        </select>
        <button type="submit">＋</button>
      </form>
    </div>

    <div class="grp-tabs">
      <button
        v-for="g in ['全部', ...GROUPS]"
        :key="g"
        :class="{ on: activeTab === g }"
        @click="activeTab = g"
      >
        {{ g }} <span class="cnt">{{ groupCount[g] || 0 }}</span>
      </button>
    </div>

    <div class="panel-body">
      <table v-if="visible.length">
        <thead>
          <tr>
            <th>名称</th>
            <th>最新</th>
            <th>涨跌</th>
            <th>主力</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in visible"
            :key="r.key"
            :class="{ active: r.key === activeKey }"
            @click="emit('select', r)"
          >
            <td>
              <div class="name">{{ r.name }}</div>
              <div class="code mono">{{ r.code }}</div>
            </td>
            <td class="mono" :class="trendClass(r.pct_chg)">{{ num(r.price) }}</td>
            <td class="mono" :class="trendClass(r.pct_chg)">{{ signPct(r.pct_chg) }}</td>
            <td class="mono" :class="trendClass(r.main_net_inflow)">{{ money(r.main_net_inflow) }}</td>
            <td class="ops">
              <select
                class="grp-mini"
                :value="r.grp || '观察池'"
                title="改分组"
                @click.stop
                @change="emit('setGroup', { key: r.key, group: $event.target.value })"
              >
                <option v-for="g in GROUPS" :key="g" :value="g">{{ g.slice(0, 2) }}</option>
              </select>
              <span class="del" title="移除" @click.stop="emit('remove', r.key)">×</span>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty">
        {{ activeTab === '全部' ? '还没有自选，输入代码添加' : `${activeTab}还没有股票` }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.watch {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-body {
  flex: 1;
  min-height: 0;
}

.count {
  color: var(--dim);
  font-size: 11px;
}

.add-form {
  display: flex;
  gap: 4px;
}

.add-form input {
  width: 84px;
  padding: 3px 7px;
  font-size: 11px;
}

.grp-select {
  font-size: 11px;
  padding: 2px 2px;
  width: 66px;
}

.add-form button {
  padding: 2px 8px;
}

.grp-tabs {
  display: flex;
  gap: 2px;
  padding: 0 8px;
  border-bottom: 1px solid var(--border);
}

.grp-tabs button {
  padding: 4px 8px;
  font-size: 11px;
  color: var(--muted);
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  border-radius: 0;
}

.grp-tabs button.on {
  color: var(--accent);
  border-bottom-color: var(--accent);
}

.grp-tabs .cnt {
  color: var(--dim);
  font-size: 10px;
}

.ops {
  white-space: nowrap;
}

.grp-mini {
  font-size: 10px;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 1px 2px;
}

.name {
  max-width: 76px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.code {
  font-size: 10px;
  color: var(--dim);
}

.del {
  color: var(--dim);
  padding: 0 3px;
  font-size: 14px;
  line-height: 1;
}

.del:hover {
  color: var(--up);
}

.err {
  padding: 6px 12px;
  color: var(--up);
  font-size: 11px;
}
</style>
