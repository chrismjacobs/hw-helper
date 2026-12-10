<script setup>
import { computed } from 'vue'
import { ICONS } from './icons.js'

const props = defineProps({
  name: String,
  size: { type: Number, default: 24 },
  width: { type: Number, default: 2.4 },
  fill: { type: String, default: 'none' },
})
const shapes = computed(() => ICONS[props.name] || ICONS.star)
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" :fill="fill" stroke="currentColor"
       :stroke-width="width" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <component :is="s.t" v-for="(s, i) in shapes" :key="i" v-bind="s.a" />
  </svg>
</template>
