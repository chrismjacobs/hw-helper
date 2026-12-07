<script setup>
import { watchEffect } from 'vue'
import { offline } from './lib/offline.js'
import { sound } from './lib/sound.js'
import { mix } from './lib/util.js'

const DEFAULT_ACCENT = '#2f7d5a'
const THEMED = ['--green', '--deep', '--line', '--bg', '--card', '--field']

// The app colour (accent) tints the whole interface. The default keeps the stylesheet's own palette.
function accentVars(accent, dark) {
  if (dark) {
    return {
      '--green': mix(accent, '#ffffff', 0.3), '--deep': mix(accent, '#000000', 0.25),
      '--line': mix('#141a17', accent, 0.45), '--bg': mix('#0b0f0d', accent, 0.12),
      '--card': mix('#141a17', accent, 0.25), '--field': mix('#0b0f0d', accent, 0.15),
    }
  }
  return {
    '--green': accent, '--deep': mix(accent, '#000000', 0.38),
    '--line': mix(accent, '#ffffff', 0.65), '--bg': mix('#f7f7f4', accent, 0.07),
  }
}

// Apply the child's colour scheme (explicit hex values; no CSS light-dark(), see CLAUDE.md §6).
watchEffect(() => {
  const s = offline.bundle?.settings
  const root = document.documentElement
  const dark = s?.colors?.theme === 'dark'
  root.dataset.theme = dark ? 'dark' : 'light'
  for (const k of THEMED) root.style.removeProperty(k)
  if (s?.colors) {
    root.style.setProperty('--stroke', s.colors.stroke)
    root.style.setProperty('--paper', s.colors.paper)
    root.style.setProperty('--star', s.colors.highlight || '#ff9a1f')
    const accent = s.colors.accent || DEFAULT_ACCENT
    if (accent.toLowerCase() !== DEFAULT_ACCENT) {
      for (const [k, v] of Object.entries(accentVars(accent, dark))) root.style.setProperty(k, v)
    }
  }
  sound.on = s ? s.sound !== false : true
})
</script>

<template>
  <router-view />
</template>
