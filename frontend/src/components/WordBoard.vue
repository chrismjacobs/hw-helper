<script setup>
// A row of 1–4 WritingBoards. Watches, traces or quizzes the characters in sequence.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import WritingBoard from './WritingBoard.vue'
import { LENIENCY, mix } from '../lib/util.js'

const props = defineProps({
  chars: { type: Array, required: true },
  settings: { type: Object, required: true },
  loader: { type: Function, required: true },
  maxSize: { type: Number, default: 680 }, // largest square (px) for a single character
})

const wrap = ref(null)
const boards = [] // template refs, indexed by position (v-for ref arrays are not ordered)
const width = ref(600)
const current = ref(-1)
const burstText = ref('')
const bursting = ref(false)
let run = 0

const n = computed(() => props.chars.length)
const multi = computed(() => n.value > 1)
const size = computed(() => {
  const h = Math.max(window.innerHeight - 220, 300)
  return Math.floor(Math.max(110, Math.min(n.value === 1 ? props.maxSize : 300, (width.value - 10 * (n.value - 1)) / n.value, h)))
})
const colors = computed(() => props.settings.colors)
const hint = computed(() => (props.settings.hint_after_misses > 0 ? props.settings.hint_after_misses : false))
const leniency = computed(() => LENIENCY[props.settings.strictness] ?? 1)

let ro
onMounted(() => {
  width.value = wrap.value.clientWidth
  ro = new ResizeObserver(() => {
    const w = wrap.value?.clientWidth
    if (w && Math.abs(w - width.value) >= 4) width.value = w
  })
  ro.observe(wrap.value)
})
onBeforeUnmount(() => { run++; ro?.disconnect() })

const writers = () => boards.slice(0, n.value).map((b) => b?.writer).filter(Boolean)
const kept = ref([])
// Per character after it is written: 'good' (within the 3-star slips) or 'slip'; '' before.
const results = ref([])
const resultFor = (slips) => (slips <= (props.settings.stars?.three ?? 0) ? 'good' : 'slip')
const stateOf = (i) => (current.value < 0 || kept.value.includes(i) ? '' : i === current.value ? 'now' : i > current.value ? 'wait' : '')

function cancel() {
  run++
  current.value = -1
  results.value = []
  for (const w of writers()) { w.cancelQuiz(); w.hideCharacter() }
}

async function watchAll(onDone) {
  cancel()
  const r = run
  await nextTick()
  for (const w of writers()) { w.updateColor('outlineColor', colors.value.outline); w.showOutline() }
  for (let k = 0; k < writers().length; k++) {
    if (r !== run) return
    current.value = multi.value ? k : -1
    await writers()[k].animateCharacter()
  }
  if (r !== run) return
  current.value = -1
  onDone?.()
}

// memory = 寫 mode (no outline unless the parent allows a faint one).
// keep: positions already written well; they are shown and skipped. onComplete gets the slips in
// this run and the slips per position (null for the kept ones).
async function quiz({ memory, keep = [], onCorrect, onMistake, onCharDone, onComplete }) {
  cancel()
  const r = run
  await nextTick()
  kept.value = keep
  results.value = writers().map((_, k) => (keep.includes(k) ? 'good' : ''))
  const faint = memory && props.settings.write_mode?.faint_outline
  writers().forEach((w, k) => {
    if (keep.includes(k)) { w.showCharacter(); return }
    if (memory && !faint) { w.hideOutline(); return }
    w.updateColor('outlineColor', faint ? mix(colors.value.outline, colors.value.paper, 0.6) : colors.value.outline)
    w.showOutline()
  })
  let mistakes = 0
  const perChar = writers().map(() => null)
  const todo = writers().map((_, k) => k).filter((k) => !keep.includes(k))
  const go = (j) => {
    if (r !== run) return
    if (j >= todo.length) { current.value = -1; onComplete?.(mistakes, perChar); return }
    const k = todo[j]
    current.value = multi.value ? k : -1
    writers()[k].quiz({
      onCorrectStroke: () => onCorrect?.(),
      onMistake: (d) => onMistake?.(d),
      onComplete: (d) => {
        mistakes += d.totalMistakes
        perChar[k] = d.totalMistakes
        results.value[k] = resultFor(d.totalMistakes)
        writers()[k].showCharacter()
        if (j < todo.length - 1) onCharDone?.(k)
        go(j + 1)
      },
    })
  }
  go(0)
}

function showAll() {
  for (const w of writers()) w.showCharacter()
}

function burst(stars) {
  burstText.value = '⭐'.repeat(Math.max(1, stars))
  bursting.value = false
  requestAnimationFrame(() => { bursting.value = true })
}

defineExpose({ cancel, watchAll, quiz, showAll, burst })
</script>

<template>
  <div ref="wrap" class="wrap">
    <div class="boards">
      <WritingBoard v-for="(c, i) in chars" :key="i + c" :ref="(el) => { boards[i] = el }" :char="c" :size="size" :colors="colors"
                    :leniency="leniency" :hint="hint" :loader="loader" :state="stateOf(i)" :result="results[i] || ''" :multi="multi" />
      <div class="burst" :class="{ on: bursting }" @animationend="bursting = false"><span>{{ burstText }}</span></div>
    </div>
  </div>
</template>

<style scoped>
.wrap { width: 100% }
.boards { position: relative; display: flex; gap: 10px; justify-content: center; flex-wrap: nowrap }
.burst { position: absolute; inset: 0; display: grid; place-items: center; pointer-events: none; opacity: 0 }
.burst.on { animation: pop 1.6s ease-out }
.burst span { font-size: clamp(60px, 12vw, 120px) }
@keyframes pop { 0% { opacity: 0; transform: scale(.4) } 20% { opacity: 1; transform: scale(1.1) } 70% { opacity: 1; transform: scale(1) } 100% { opacity: 0; transform: scale(1.2) } }
</style>
