<script setup>
// A golden ring (Homework Quest's reward for time saved).
defineProps({ size: { type: Number, default: 24 }, dim: Boolean })
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" aria-hidden="true" :style="{ opacity: dim ? 0.45 : 1 }">
    <circle cx="12" cy="12" r="8" fill="none" stroke="#B8860B" stroke-width="5" />
    <circle cx="12" cy="12" r="8" fill="none" stroke="#F5C451" stroke-width="3.4" />
    <path d="M6.6 8.4 A6.6 6.6 0 0 1 12 5.4" fill="none" stroke="#FFF3C4" stroke-width="1.6" stroke-linecap="round" />
  </svg>
</template>
