<script setup>
// One zhuyin syllable rendered vertically, as in Taiwanese textbooks:
// symbols stacked top-to-bottom, tone mark to the right, neutral-tone dot on top.
import { computed } from 'vue'

const props = defineProps({ syl: { type: String, default: '' }, size: { type: Number, default: 22 } })
const TONES = 'ˊˇˋ'
const parts = computed(() => {
  const s = props.syl || ''
  const neutral = s.includes('˙')
  const tone = [...s].find((c) => TONES.includes(c)) || ''
  const symbols = [...s].filter((c) => c !== '˙' && !TONES.includes(c))
  return { neutral, tone, symbols }
})
</script>

<template>
  <span class="syl zh" :style="{ fontSize: size + 'px' }" :aria-label="syl">
    <span class="col">
      <span v-if="parts.neutral" class="dot">˙</span>
      <span v-for="(c, i) in parts.symbols" :key="i">{{ c }}</span>
    </span>
    <span class="tone">{{ parts.tone }}</span>
  </span>
</template>

<style scoped>
.syl { display: inline-flex; align-items: center; line-height: 1; font-weight: 700 }
.col { display: flex; flex-direction: column; align-items: center }
.col span { display: block; height: 1em }
.dot { height: .6em !important; line-height: .6 }
.tone { font-size: .7em; width: .6em; align-self: center }
</style>
