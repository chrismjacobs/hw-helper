<script setup>
import { watchEffect } from 'vue'
import { offline } from './lib/offline.js'
import { sound } from './lib/sound.js'

// Apply the child's colour scheme (explicit hex values; no CSS light-dark(), see CLAUDE.md §6).
watchEffect(() => {
  const s = offline.bundle?.settings
  const root = document.documentElement
  root.dataset.theme = s?.colors?.theme === 'dark' ? 'dark' : 'light'
  if (s?.colors) {
    root.style.setProperty('--stroke', s.colors.stroke)
    root.style.setProperty('--paper', s.colors.paper)
    root.style.setProperty('--star', s.colors.highlight || '#ff9a1f')
  }
  sound.on = s ? s.sound !== false : true
})
</script>

<template>
  <router-view />
</template>
