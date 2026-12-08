<script setup>
// One English word, one box per letter. The child writes each letter with the Apple Pencil; iPadOS
// Scribble turns it into a typed letter, which is checked against the word. One letter per box means
// Scribble has no word to guess, so it cannot autocorrect a misspelling.
//   copy:  the letters show faintly and are checked as they are written (1 star, like 描).
//   spell: from the spoken word only; feedback per letter or on Done (settings.spelling.feedback).
import { computed, nextTick, ref, watch } from 'vue'
import { cleanInput, judgeLetter } from '../lib/english.js'
import * as snd from '../lib/sound.js'

const props = defineProps({
  word: { type: String, required: true },
  mode: { type: String, default: 'spell' }, // copy | spell
  settings: { type: Object, default: null },
  size: { type: Number, default: 84 },
})
const emit = defineEmits(['complete', 'slip'])

const sp = computed(() => props.settings?.spelling || { case: 'fix', feedback: 'each', spare: 0 })
const hintAfter = computed(() => props.settings?.hint_after_misses ?? 3)
const atEnd = computed(() => props.mode === 'spell' && sp.value.feedback === 'end')
const letters = computed(() => [...props.word])
const isLetter = (c) => /[A-Za-z]/.test(c)

const boxes = ref([])
const inputs = ref([])
const slips = ref(0)
const finished = ref(false)

function reset() {
  const n = letters.value.length + (atEnd.value ? sp.value.spare || 0 : 0)
  // Apostrophes are given: the test is the letters.
  boxes.value = Array.from({ length: n }, (_, i) => {
    const c = letters.value[i]
    return c !== undefined && !isLetter(c) ? { val: c, state: 'given', misses: 0 } : { val: '', state: '', misses: 0 }
  })
  slips.value = 0
  finished.value = false
  nextTick(() => inputs.value.forEach((el, i) => el && (el.value = boxes.value[i]?.val || '')))
}
watch(() => [props.word, props.mode, atEnd.value], reset, { immediate: true })

const locked = (b) => ['ok', 'case', 'given'].includes(b.state)

function onInput(i, e) {
  const chars = [...cleanInput(e.target.value)]
  if (!chars.length) { setBox(i, ''); return }
  // If two letters landed in one box, carry the rest into the next empty boxes.
  let at = i
  chars.forEach((c, k) => {
    while (k > 0 && boxes.value[at] && (locked(boxes.value[at]) || boxes.value[at].val)) at++
    if (boxes.value[at]) setBox(at, c)
  })
}

function setBox(i, c) {
  const b = boxes.value[i]
  const el = inputs.value[i]
  if (locked(b) || finished.value) { if (el) el.value = b.val; return }
  b.val = c
  if (el) el.value = c
  if (!c || atEnd.value) return
  const want = letters.value[i]
  if (want === undefined) return
  const j = judgeLetter(c, want, sp.value.case)
  if (j === 'wrong') {
    snd.oops()
    slips.value += 1
    b.misses += 1
    b.state = 'wrong'
    emit('slip', { misses: b.misses, hint: hintAfter.value > 0 && b.misses >= hintAfter.value })
    setTimeout(() => {
      if (b.state !== 'wrong') return
      b.state = ''
      b.val = ''
      if (inputs.value[i]) inputs.value[i].value = ''
    }, 700)
    return
  }
  snd.tick()
  b.state = j
  b.val = want // show the letter as it should be (case fixed, look-alikes replaced)
  if (el) el.value = want
  if (boxes.value.every(locked)) finish()
}

// Feedback 'end': mark every box at once.
function check() {
  boxes.value.forEach((b, i) => {
    if (b.state === 'given') return
    const want = letters.value[i]
    if (want === undefined) {
      b.state = b.val ? 'wrong' : 'spare'
      if (b.val) slips.value += 1
      return
    }
    const j = judgeLetter(b.val, want, sp.value.case)
    b.state = j === 'wrong' ? 'missed' : j
    if (j === 'wrong') slips.value += 1
    else { b.val = want; if (inputs.value[i]) inputs.value[i].value = want }
  })
  finish()
}

function finish() {
  finished.value = true
  emit('complete', { mistakes: slips.value, letters: letters.value.filter(isLetter).length })
}

// Faint letter: always in copy mode; in spell mode after `hint_after_misses` misses on that letter.
function hintFor(i) {
  const want = letters.value[i] || ''
  if (props.mode === 'copy') return want
  const b = boxes.value[i]
  return !atEnd.value && hintAfter.value && b.misses >= hintAfter.value ? want : ''
}

const anyWritten = computed(() => boxes.value.some((b) => b.val && b.state !== 'given'))
defineExpose({ reset, check, finished, anyWritten, slips })
</script>

<template>
  <div class="spell-boxes" :style="{ '--s': size + 'px' }" lang="en">
    <div v-for="(b, i) in boxes" :key="word + i" class="box" :class="[b.state, { given: b.state === 'given' }]">
      <input
        :ref="(el) => (inputs[i] = el)"
        type="text" inputmode="none" lang="en"
        autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"
        :aria-label="`Letter ${i + 1}`"
        :placeholder="hintFor(i)"
        :readonly="finished || locked(b)"
        @input="onInput(i, $event)"
      />
      <span v-if="b.state === 'missed'" class="should" aria-hidden="true">{{ letters[i] }}</span>
    </div>
  </div>
</template>

<style scoped>
.spell-boxes { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center }
.box {
  position: relative; width: var(--s); height: calc(var(--s) * 1.15); border-radius: 10px; border: 3px solid var(--line);
  background-color: var(--paper);
  /* four-line guide: top line, dashed middle, red baseline, descender line */
  background-image:
    linear-gradient(var(--line), var(--line)), repeating-linear-gradient(90deg, var(--line) 0 6px, transparent 6px 12px),
    linear-gradient(#e2a8a0, #e2a8a0), linear-gradient(var(--line), var(--line));
  background-size: 100% 1px, 100% 1px, 100% 2px, 100% 1px;
  background-position: 0 18%, 0 42%, 0 68%, 0 90%;
  background-repeat: no-repeat;
}
.box input {
  width: 100%; height: 100%; border: 0; background: transparent; text-align: center; color: #22302a; outline: none;
  font: 500 calc(var(--s) * 0.72) / 1 "Fredoka", "Comic Sans MS", system-ui, sans-serif; padding: 0 0 calc(var(--s) * 0.1);
  -webkit-user-select: text; user-select: text;
}
.box input::placeholder { color: #22302a; opacity: .2 }
.box.ok { border-color: var(--green); background-color: #e7f5ec }
.box.case { border-color: var(--star); background-color: #fff2dc }
.box.wrong { border-color: var(--red); background-color: #fbe4e1; animation: shake .3s }
.box.missed { border-color: var(--red); background-color: #fbe4e1 }
.box.missed input { text-decoration: line-through; text-decoration-color: var(--red); opacity: .6 }
.box.given { width: calc(var(--s) * .45); border-style: dashed }
.box.spare { opacity: .45 }
.should { position: absolute; top: -.9em; left: 0; right: 0; text-align: center; color: var(--green); font-weight: 700; font-size: calc(var(--s) * .32) }
@keyframes shake { 25% { transform: translateX(-5px) } 75% { transform: translateX(5px) } }
</style>
