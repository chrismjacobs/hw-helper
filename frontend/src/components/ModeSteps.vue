<script setup>
import { computed } from 'vue'

const props = defineProps({ mode: String, writeLocked: Boolean, testOnly: Boolean })
defineEmits(['select'])
const ALL = [
  { m: 'watch', k: '看', e: 'Watch' },
  { m: 'trace', k: '描', e: 'Trace · ⭐' },
  { m: 'write', k: '寫', e: 'From memory · ⭐⭐⭐' },
]
// Test mode: only 寫, shown as a single "test" step.
const steps = computed(() => (props.testOnly ? [{ m: 'write', k: '測驗 寫', e: 'Test · from memory' }] : ALL))
</script>

<template>
  <div class="steps zh" :class="{ one: testOnly }" role="group" aria-label="關卡">
    <button v-for="s in steps" :key="s.m" class="step" :class="{ on: mode === s.m }"
            :disabled="s.m === 'write' && writeLocked" :aria-pressed="mode === s.m" @click="$emit('select', s.m)">
      <span class="k">{{ s.k }}</span>
      <span class="e">{{ s.m === 'write' && writeLocked ? '🔒 描 first' : s.e }}</span>
    </button>
  </div>
</template>

<style scoped>
.steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px }
.steps.one { grid-template-columns: minmax(0, 1fr) }
.step { background: var(--card); border-radius: 16px; padding: 10px 8px; min-height: 84px; box-shadow: 0 4px 0 var(--line); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px }
.step:active:not(:disabled) { transform: translateY(3px); box-shadow: 0 1px 0 var(--line) }
.k { font-size: 26px; font-weight: 700 }
.e { font-size: 14px; color: var(--soft) }
.step.on { background: var(--green); color: #fff; box-shadow: 0 4px 0 var(--deep) }
.step.on .e { color: #ffffffcc }
</style>
