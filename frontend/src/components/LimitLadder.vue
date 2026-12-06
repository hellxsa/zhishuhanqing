<script setup>
import { computed } from 'vue'
import { money } from '../format'

const props = defineProps({
  ladder: { type: Array, default: () => [] },
  stats: { type: Object, default: () => ({}) },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['pick'])

/** 空梯队不渲染；按板高降序 */
const columns = computed(() => props.ladder.filter((l) => l.stocks?.length))

/** 板高越高颜色越饱和，视觉上一眼看出高度 */
function heat(board, maxBoard) {
  if (!maxBoard) return 'var(--panel-2)'
  const t = Math.min(board / Math.max(maxBoard, 2), 1)
  const alpha = 0.1 + t * 0.55
  return `rgba(245, 69, 92, ${alpha.toFixed(2)})`
}

const maxBoard = computed(() => Math.max(...props.ladder.map((l) => l.board), 0))
</script>

<template>
  <div class="panel ladder">
    <div class="panel-head">
      <span>
        涨停梯队
        <span v-if="stats.limit_up_count != null" class="num mono">
          {{ stats.limit_up_count }}涨 / {{ stats.broken_count }}炸
        </span>
      </span>
      <span class="hint">{{ loading ? '加载中…' : `最高 ${stats.max_board || 0} 板` }}</span>
    </div>

    <div class="track">
      <div v-for="col in columns" :key="col.board" class="column">
        <div class="col-head" :style="{ background: heat(col.board, maxBoard) }">
          <span class="board">{{ col.label }}</span>
          <span class="cnt mono">{{ col.count }}</span>
        </div>
        <div class="col-body">
          <div
            v-for="s in col.stocks"
            :key="s.code"
            class="stock"
            @click="emit('pick', s)"
          >
            <div class="row1">
              <span class="name">{{ s.name }}</span>
              <span class="stat mono">{{ s.stat || '—' }}</span>
            </div>
            <div class="row2">
              <span class="ind">{{ s.industry || '—' }}</span>
              <span class="seal mono">{{ money(s.seal_amount) }}</span>
            </div>
          </div>
        </div>
      </div>

      <div v-if="!columns.length && !loading" class="empty">今日无涨停数据</div>
    </div>
  </div>
</template>

<style scoped>
.ladder {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.num {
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

.track {
  flex: 1;
  min-height: 0;
  display: flex;
  gap: 6px;
  padding: 8px;
  overflow-x: auto;
  overflow-y: hidden;
}

.column {
  flex: 0 0 auto;
  min-width: 132px;
  max-width: 150px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  background: var(--panel-2);
}

.col-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 9px;
  font-size: 11px;
  font-weight: 500;
  border-bottom: 1px solid var(--border);
}

.board {
  letter-spacing: 0.3px;
}

.cnt {
  color: var(--muted);
  font-weight: 400;
}

.col-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.stock {
  padding: 5px 9px;
  border-bottom: 1px solid rgba(34, 40, 52, 0.5);
  cursor: pointer;
}

.stock:hover {
  background: #1e2534;
}

.row1 {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px;
}

.name {
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stat {
  font-size: 10px;
  color: var(--up);
  flex: 0 0 auto;
}

.row2 {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px;
  margin-top: 2px;
}

.ind {
  font-size: 10px;
  color: var(--dim);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.seal {
  font-size: 10px;
  color: var(--muted);
  flex: 0 0 auto;
}
</style>
