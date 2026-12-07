<script setup>
defineProps({ stars: { type: Number, default: 0 }, size: { type: Number, default: 34 } })
</script>

<template>
  <div class="stars" :style="{ fontSize: size + 'px' }" :aria-label="`${stars} / 3 stars`">
    <i v-for="n in 3" :key="n" :class="{ on: n <= stars }">★</i>
  </div>
</template>

<style scoped>
.stars { letter-spacing: 6px; line-height: 1.1 }
i { font-style: normal; color: var(--line) }
i.on { color: var(--star) }
</style>
