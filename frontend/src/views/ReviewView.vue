<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import BoardHeatmap from '../components/BoardHeatmap.vue'
import LimitLadder from '../components/LimitLadder.vue'
import LhbTable from '../components/LhbTable.vue'
import RankList from '../components/RankList.vue'

const props = defineProps({
  rankRows: { type: Array, default: () => [] },
  phase: { type: String, default: '' },
})

const emit = defineEmits(['pick'])

const kind = ref('concept')
const bottomTab = ref('ladder')
const boardRows = ref([])
const ladder = ref([])
const ladderStats = ref({})
const lhbRows = ref([])
const lhbStats = ref({})
const loadingBoard = ref(false)
const loadingLadder = ref(false)
const loadingLhb = ref(false)
const error = ref('')
const boardDate = ref('')

async function loadBoard(force = false) {
  loadingBoard.value = true
  try {
    const res = await api.board({ kind: kind.value, sort: 'pct_chg', order: 'desc', limit: 80, force })
    boardRows.value = res.rows
    boardDate.value = res.meta.kind === 'concept' ? '概念板块' : '行业板块'
    error.value = ''
  } catch (e) {
    error.value = `板块加载失败：${e.message}`
    boardRows.value = []
  } finally {
    loadingBoard.value = false
  }
}

async function loadLadder(force = false) {
  loadingLadder.value = true
  try {
    const res = await api.limitup(force)
    ladder.value = res.ladder
    ladderStats.value = res.stats
  } catch (e) {
    error.value = `涨停数据加载失败：${e.message}`
  } finally {
    loadingLadder.value = false
  }
}

function switchKind(k) {
  if (kind.value === k) return
  kind.value = k
  loadBoard()
}

async function loadLhb(force = false) {
  if (lhbRows.value.length && !force) return
  loadingLhb.value = true
  try {
    const res = await api.lhb(7, force)
    lhbRows.value = res.rows
    lhbStats.value = res.stats
  } catch (e) {
    error.value = `龙虎榜加载失败：${e.message}`
  } finally {
    loadingLhb.value = false
  }
}

watch(bottomTab, (v) => {
  if (v === 'lhb') loadLhb()
})

let timer = null

onMounted(() => {
  loadBoard()
  loadLadder()
  // 复盘数据变化慢，交易时段 60 秒刷新一次即可
  timer = setInterval(() => {
    if (props.phase === 'trading') {
      loadBoard()
      loadLadder()
    }
  }, 60000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div class="review">
    <section class="top">
      <div class="heat-wrap">
        <div class="kind-tabs">
          <button :class="{ on: kind === 'concept' }" @click="switchKind('concept')">概念板块</button>
          <button :class="{ on: kind === 'industry' }" @click="switchKind('industry')">行业板块</button>
        </div>
        <BoardHeatmap :rows="boardRows" :loading="loadingBoard" @select="emit('pick', { name: $event })" />
      </div>

      <RankList
        class="flow-rank"
        title="主力净流入 TOP"
        :rows="rankRows"
        metric="main_net_inflow"
        @select="emit('pick', $event)"
      />
    </section>

    <div class="bottom">
      <div class="bottom-tabs">
        <button :class="{ on: bottomTab === 'ladder' }" @click="bottomTab = 'ladder'">涨停梯队</button>
        <button :class="{ on: bottomTab === 'lhb' }" @click="bottomTab = 'lhb'">龙虎榜</button>
      </div>

      <LimitLadder
        v-if="bottomTab === 'ladder'"
        :ladder="ladder"
        :stats="ladderStats"
        :loading="loadingLadder"
        @pick="emit('pick', $event)"
      />
      <LhbTable
        v-else
        :rows="lhbRows"
        :stats="lhbStats"
        :loading="loadingLhb"
        @pick="emit('pick', $event)"
      />
    </div>

    <div v-if="error" class="banner">{{ error }}</div>
  </div>
</template>

<style scoped>
.review {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-rows: minmax(200px, 52%) minmax(200px, 1fr);
  gap: 10px;
  position: relative;
}

.top {
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 232px;
  gap: 10px;
}

.heat-wrap {
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.kind-tabs {
  display: flex;
  gap: 4px;
}

.kind-tabs button {
  padding: 3px 12px;
  font-size: 11px;
  color: var(--muted);
}

.kind-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.flow-rank {
  min-height: 0;
}

.bottom {
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.bottom-tabs {
  display: flex;
  gap: 4px;
}

.bottom-tabs button {
  padding: 3px 12px;
  font-size: 11px;
  color: var(--muted);
}

.bottom-tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.bottom > .panel {
  flex: 1;
  min-height: 0;
}

.banner {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 6px 12px;
  border-radius: 6px;
  background: rgba(245, 69, 92, 0.1);
  border: 1px solid rgba(245, 69, 92, 0.3);
  color: #ff8a99;
  font-size: 12px;
}

@media (max-width: 1180px) {
  .top {
    grid-template-columns: 1fr;
  }
  .flow-rank {
    display: none;
  }
}
</style>
