<script setup>
// 4-digit parent PIN keypad.
import { ref } from 'vue'

const emit = defineEmits(['done'])
const digits = ref('')

function tap(d) {
  if (digits.value.length >= 4) return
  digits.value += d
  if (digits.value.length === 4) {
    const pin = digits.value
    setTimeout(() => { emit('done', pin); digits.value = '' }, 120)
  }
}
</script>

<template>
  <div class="dp">
    <div class="dots"><span v-for="n in 4" :key="n" class="dot" :class="{ on: digits.length >= n }"></span></div>
    <div class="keys">
      <button v-for="d in ['1','2','3','4','5','6','7','8','9']" :key="d" class="key" @click="tap(d)">{{ d }}</button>
      <span></span>
      <button class="key" @click="tap('0')">0</button>
      <button class="key" aria-label="delete" @click="digits = digits.slice(0, -1)">⌫</button>
    </div>
  </div>
</template>

<style scoped>
.dp { display: flex; flex-direction: column; align-items: center; gap: 16px }
.dots { display: flex; gap: 14px }
.dot { width: 18px; height: 18px; border-radius: 50%; border: 3px solid var(--green) }
.dot.on { background: var(--green) }
.keys { display: grid; grid-template-columns: repeat(3, 76px); gap: 10px }
.key { height: 64px; font-size: 26px; background: var(--card); border-radius: 14px; box-shadow: 0 3px 0 var(--line) }
</style>
