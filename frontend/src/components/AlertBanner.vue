<script setup>
import { computed } from 'vue'
import { signPct, trendClass } from '../format'

/**
 * 止盈止损触发横幅。
 * 触发的告警只在首次触发时弹系统通知（triggered_at 只写一次），
 * 横幅常驻直到用户逐条关闭或全部删除。
 */
const props = defineProps({
  rows: { type: Array, default: () => [] },
})
const emit = defineEmits(['dismiss', 'remove', 'pick'])

const triggered = computed(() => props.rows.filter((r) => r.triggered))

function label(r) {
  return r.kind === 'take_profit' ? '止盈' : '止损'
}

function dirText(r) {
  return r.kind === 'take_profit' ? '已达到' : '已跌破'
}
</script>

<template>
  <div v-if="triggered.length" class="alert-banner">
    <div
      v-for="r in triggered"
      :key="r.id"
      class="alert-item"
      @click="emit('pick', { code: r.code, name: r.name })"
    >
      <span class="ic">⚠️</span>
      <span class="kind" :class="r.kind">{{ label(r) }}触发</span>
      <b>{{ r.name }}</b>
      <span class="mono">现价 {{ r.price }} {{ dirText(r) }}目标 {{ r.target }}</span>
      <span class="act" title="删除该告警" @click.stop="emit('remove', r.id)">✕ 删除</span>
      <span class="act" title="关闭横幅" @click.stop="emit('dismiss', r.id)">忽略</span>
    </div>
  </div>
</template>

<style scoped>
.alert-banner {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 8px;
}

.alert-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 12px;
  border-radius: 8px;
  background: rgba(245, 69, 92, 0.12);
  border: 1px solid rgba(245, 69, 92, 0.45);
  color: #ffb3bd;
  font-size: 12px;
  cursor: pointer;
  animation: pulse 1.6s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    background: rgba(245, 69, 92, 0.12);
  }
  50% {
    background: rgba(245, 69, 92, 0.22);
  }
}

.alert-item b {
  color: var(--text);
}

.kind {
  font-weight: 500;
}

.kind.take_profit {
  color: #ff8a99;
}

.kind.stop_loss {
  color: #7ee2b8;
}

.ic {
  font-size: 13px;
}

.act {
  margin-left: auto;
  color: var(--dim);
  font-size: 11px;
}

.act:first-of-type {
  margin-left: auto;
}

.act + .act {
  margin-left: 12px;
}

.act:hover {
  color: var(--text);
}
</style>
