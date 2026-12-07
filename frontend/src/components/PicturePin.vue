<script setup>
// 4-picture PIN for children: tap 4 pictures in order.
import { ref } from 'vue'
import { PIN_PICTURES } from '../lib/util.js'

const emit = defineEmits(['done'])
const picked = ref([])

function tap(i) {
  if (picked.value.length >= 4) return
  picked.value.push(i)
  if (picked.value.length === 4) {
    const pin = [...picked.value]
    setTimeout(() => { emit('done', pin); picked.value = [] }, 150)
  }
}
</script>

<template>
  <div class="pp">
    <div class="dots" aria-live="polite">
      <span v-for="n in 4" :key="n" class="dot">{{ picked[n - 1] !== undefined ? PIN_PICTURES[picked[n - 1]] : '' }}</span>
    </div>
    <div class="keys">
      <button v-for="(p, i) in PIN_PICTURES" :key="i" class="key" :aria-label="`picture ${i + 1}`" @click="tap(i)">{{ p }}</button>
    </div>
    <button class="pill small" :disabled="!picked.length" @click="picked.pop()">⌫ Back</button>
  </div>
</template>

<style scoped>
.pp { display: flex; flex-direction: column; align-items: center; gap: 14px }
.dots { display: flex; gap: 10px }
.dot { width: 56px; height: 56px; border-radius: 14px; background: var(--card); box-shadow: inset 0 0 0 3px var(--line); display: grid; place-items: center; font-size: 32px }
.keys { display: grid; grid-template-columns: repeat(3, 84px); gap: 12px }
.key { height: 84px; font-size: 44px; background: var(--card); border-radius: 18px; box-shadow: 0 4px 0 var(--line) }
.key:active { transform: translateY(3px); box-shadow: 0 1px 0 var(--line) }
</style>
