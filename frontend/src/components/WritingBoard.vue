<script setup>
// One 田字格 with one Hanzi Writer instance.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import HanziWriter from 'hanzi-writer'

const props = defineProps({
  char: { type: String, required: true },
  size: { type: Number, required: true },
  colors: { type: Object, required: true },
  leniency: { type: Number, default: 1 },
  hint: { type: [Number, Boolean], default: 3 },
  loader: { type: Function, required: true }, // (char) => Promise<strokeData>
  state: { type: String, default: '' }, // '' | 'now' | 'wait'
  result: { type: String, default: '' }, // '' | 'good' (no slips to fix: light green) | 'slip' (light yellow)
  multi: Boolean,
})

const host = ref(null)
const board = ref(null)
let writer = null

const inner = () => props.size - (props.multi ? 8 : 10)

function create() {
  const s = inner()
  writer = HanziWriter.create(host.value, props.char, {
    width: s,
    height: s,
    padding: Math.round(s * 0.06),
    showCharacter: false,
    showOutline: true,
    strokeColor: props.colors.stroke,
    outlineColor: props.colors.outline,
    highlightColor: props.colors.highlight || '#ff9a1f',
    drawingColor: props.colors.drawing,
    drawingWidth: Math.max(10, s / 26),
    strokeAnimationSpeed: 1,
    delayBetweenStrokes: 250,
    showHintAfterMisses: props.hint,
    leniency: props.leniency,
    charDataLoader: (ch, onLoad, onError) => { props.loader(ch).then(onLoad, onError) },
  })
}

// Keep the Pencil from scrolling the page while writing.
const stopScroll = (e) => e.preventDefault()

onMounted(() => {
  create()
  board.value.addEventListener('touchmove', stopScroll, { passive: false })
})
onBeforeUnmount(() => {
  board.value?.removeEventListener('touchmove', stopScroll)
  try { writer?.cancelQuiz() } catch { /* not quizzing */ }
})
watch(() => props.size, () => {
  const s = inner()
  writer?.updateDimensions({ width: s, height: s, padding: Math.round(s * 0.06) })
})

defineExpose({ get writer() { return writer } })
</script>

<template>
  <div ref="board" class="board" :class="[state, result, { multi }]" :style="{ width: size + 'px', height: size + 'px', background: colors.paper }">
    <div class="tint" aria-hidden="true"></div>
    <svg class="grid" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <line x1="50" y1="0" x2="50" y2="100" stroke="var(--line)" stroke-dasharray="2 1.6" vector-effect="non-scaling-stroke" />
      <line x1="0" y1="50" x2="100" y2="50" stroke="var(--line)" stroke-dasharray="2 1.6" vector-effect="non-scaling-stroke" />
    </svg>
    <div ref="host" class="host"></div>
    <slot />
  </div>
</template>

<style scoped>
.board { position: relative; flex: none; border: 5px solid var(--green); border-radius: 8px; box-shadow: 0 8px 0 -2px var(--line), 0 16px 34px #0000001a; touch-action: none; transition: border-color .2s, opacity .2s; -webkit-user-select: none; user-select: none }
.board.multi { border-width: 4px }
.board.multi.wait { opacity: .55 }
.board.multi.now { border-color: var(--stroke) }
/* Result tint over the paper (translucent, so it works on dark paper too). */
.tint { position: absolute; inset: 0; pointer-events: none; transition: background-color .3s }
.board.good .tint { background: rgba(76, 175, 80, .2) }
.board.slip .tint { background: rgba(255, 200, 0, .28) }
.board.good { border-color: #3a9b4f }
.board.slip { border-color: #e0a800 }
.grid { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none }
.host { position: relative }
</style>
