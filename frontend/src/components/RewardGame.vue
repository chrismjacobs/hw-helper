<script setup>
// Full-screen reward round of Bubble Blaster (public/games/bubble-blaster.html, precached for
// offline). The game counts its own playing time and posts { source: 'bubble-blaster', type: 'done' }
// when the child taps Back after time is up. `items`: shop helpers the child holds (bomb, shield,
// time); the game shows a button for each and posts { type: 'used', item } when one is tapped.
import { onBeforeUnmount, onMounted } from 'vue'

const props = defineProps({ seconds: { type: Number, default: 90 }, items: { type: Array, default: () => [] } })
const emit = defineEmits(['close', 'used'])
// Fixed when the round opens, so using an item never reloads the game.
const src = `/games/bubble-blaster.html?seconds=${props.seconds}` +
  (props.items.length ? `&items=${props.items.join(',')}` : '')

function onMessage(e) {
  if (e.origin !== location.origin || e.data?.source !== 'bubble-blaster') return
  if (e.data.type === 'done') emit('close')
  else if (e.data.type === 'used' && ['bomb', 'shield', 'time'].includes(e.data.item)) emit('used', e.data.item)
}
onMounted(() => window.addEventListener('message', onMessage))
onBeforeUnmount(() => window.removeEventListener('message', onMessage))
</script>

<template>
  <div class="game" role="dialog" aria-label="Bubble Blaster reward game">
    <iframe :src="src" title="Bubble Blaster"></iframe>
    <button class="close" aria-label="Back to the test" @click="emit('close')">✕</button>
  </div>
</template>

<style scoped>
.game { position: fixed; inset: 0; z-index: 50; background: #0b1640 }
iframe { width: 100%; height: 100%; border: 0; display: block }
.close { position: absolute; bottom: 12px; left: 12px; width: 44px; height: 44px; border-radius: 50%; background: #ffffff22; color: #fff; font-size: 20px }
</style>
