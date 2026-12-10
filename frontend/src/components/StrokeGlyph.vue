<script setup>
// A character drawn from its stroke paths (not the font), so a redrawn character shows its new shape.
defineProps({
  strokes: { type: Array, required: true },
  size: { type: Number, default: 30 },
})
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 1024 1024" aria-hidden="true">
    <g transform="translate(0, 900) scale(1, -1)">
      <path v-for="(d, i) in strokes" :key="i" :d="d" fill="currentColor" />
    </g>
  </svg>
</template>
