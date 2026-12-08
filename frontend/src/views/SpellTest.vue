<script setup>
// Trial page for English spelling with Scribble, one letter per box (not linked from the app).
// Shows the raw Scribble output for every box so its behaviour can be checked on the iPad.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import * as snd from '../lib/sound.js'

const opts = reactive(JSON.parse(localStorage.getItem('spelltest:opts') || 'null') || {
  words: 'cat, cow, six, little, zoo, swim, Ben, I',
  caseRule: 'fix',      // fix: wrong case is corrected (amber), no slip · count: wrong case is a slip
  feedback: 'each',     // each: check every letter as written · end: check on Done
  spare: 0,             // extra empty boxes (end mode only) so the length is not given away
  hintAfter: 3,         // misses on one letter before it shows faintly (0 = never)
  keyboard: 'none',     // none: inputmode=none (try to keep the keyboard away) · text: normal
  size: 84,
})
watch(opts, (o) => localStorage.setItem('spelltest:opts', JSON.stringify(o)), { deep: true })

const words = computed(() => opts.words.split(/[,\n]/).map((w) => w.trim()).filter(Boolean))
const wi = ref(0)
const word = computed(() => words.value[wi.value % Math.max(1, words.value.length)] || '')
const letters = computed(() => [...word.value])

// One state object per box.
const boxes = ref([])
const slips = ref(0)
const done = ref(false)
const log = ref([])
const inputs = ref([])

function reset() {
  const n = letters.value.length + (opts.feedback === 'end' ? Number(opts.spare) : 0)
  boxes.value = Array.from({ length: n }, () => ({ val: '', state: '', misses: 0 }))
  slips.value = 0
  done.value = false
  nextTick(() => inputs.value.forEach((el) => el && (el.value = '')))
}
watch([word, () => opts.feedback, () => opts.spare], reset, { immediate: true })

// Letters only Scribble can't tell apart by shape: size is the only clue, and a lone box has none.
const SIZE_ONLY = new Set('cosvwxzkpu')
const LOOKALIKE = { l: 'I1|', I: 'l1|', o: '0', O: '0' }

// Compare one written character with the expected letter → 'ok' | 'case' | 'wrong'.
function judge(got, want) {
  if (!got) return 'wrong'
  if (got === want) return 'ok'
  if (LOOKALIKE[want]?.includes(got)) return 'ok'
  if (got.toLowerCase() === want.toLowerCase()) {
    if (SIZE_ONLY.has(want.toLowerCase())) return 'ok'
    return opts.caseRule === 'fix' ? 'case' : 'wrong'
  }
  return 'wrong'
}

const clean = (s) => s.normalize('NFKC').replace(/\s+/g, '')
const codes = (s) => [...s].map((c) => 'U+' + c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')).join(' ')

function onInput(i, e) {
  const raw = e.target.value
  const chars = [...clean(raw)]
  log.value.unshift({ i, raw, codes: codes(raw), t: new Date().toLocaleTimeString() })
  log.value = log.value.slice(0, 30)
  // Keep one character here; if Scribble merged two letters, spill the rest into the next boxes.
  chars.forEach((c, k) => { if (boxes.value[i + k] && (k === 0 || !boxes.value[i + k].val)) setBox(i + k, c) })
  if (!chars.length) setBox(i, '')
}

function setBox(i, c) {
  const b = boxes.value[i]
  const el = inputs.value[i]
  if (b.state === 'ok' || b.state === 'case') { if (el) el.value = b.val; return } // already right: locked
  b.val = c
  if (el) el.value = c
  if (!c || opts.feedback === 'end' || done.value) return
  const want = letters.value[i]
  const j = judge(c, want)
  if (j === 'wrong') {
    snd.oops()
    slips.value += 1
    b.misses += 1
    b.state = 'wrong'
    setTimeout(() => {
      if (b.state !== 'wrong') return
      b.state = ''
      b.val = ''
      if (inputs.value[i]) inputs.value[i].value = ''
    }, 700)
  } else {
    snd.ding()
    b.state = j
    b.val = want // show the letter as it should be (fixes case and look-alikes)
    if (el) el.value = want
    if (boxes.value.slice(0, letters.value.length).every((x) => x.state === 'ok' || x.state === 'case')) finish()
  }
}

function check() {
  boxes.value.forEach((b, i) => {
    const want = letters.value[i]
    if (want === undefined) { b.state = b.val ? 'wrong' : 'spare'; if (b.val) slips.value += 1; return }
    const j = judge(b.val, want)
    b.state = j
    if (j === 'wrong') slips.value += 1
  })
  finish()
}

function finish() {
  done.value = true
  slips.value === 0 ? snd.fanfare() : snd.next()
}

const stars = computed(() => (slips.value === 0 ? 3 : slips.value <= Math.max(1, Math.ceil(letters.value.length / 3)) ? 2 : 1))
const praise = computed(() => (slips.value === 0 ? '太棒了！ Perfect!' : '做得好！ Well done!'))

function hintFor(i) {
  const b = boxes.value[i]
  if (opts.feedback !== 'each' || !opts.hintAfter || b.misses < opts.hintAfter) return ''
  return letters.value[i] || ''
}

// English read-aloud.
const canSpeak = 'speechSynthesis' in window
function say() {
  if (!canSpeak) return
  speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(word.value)
  const v = speechSynthesis.getVoices()
  u.voice = v.find((x) => x.lang === 'en-GB') || v.find((x) => /^en/i.test(x.lang)) || null
  u.lang = u.voice?.lang || 'en-GB'
  u.rate = 0.75
  speechSynthesis.speak(u)
}

function nextWord() { wi.value = (wi.value + 1) % words.value.length }
const showWord = ref(false)
</script>

<template>
  <main class="spell">
    <h1>Spelling trial · Scribble letter by letter</h1>

    <section class="card controls">
      <label>Words <input v-model="opts.words" /></label>
      <div class="row">
        <label>Case
          <select v-model="opts.caseRule">
            <option value="fix">Fix it (amber, no slip)</option>
            <option value="count">Counts as a slip</option>
          </select>
        </label>
        <label>Feedback
          <select v-model="opts.feedback">
            <option value="each">Each letter</option>
            <option value="end">On Done</option>
          </select>
        </label>
        <label>Spare boxes
          <select v-model.number="opts.spare" :disabled="opts.feedback !== 'end'">
            <option :value="0">0</option><option :value="1">1</option><option :value="2">2</option>
          </select>
        </label>
        <label>Hint after
          <select v-model.number="opts.hintAfter">
            <option :value="0">never</option><option :value="2">2</option><option :value="3">3</option>
          </select>
        </label>
        <label>Keyboard
          <select v-model="opts.keyboard">
            <option value="none">inputmode=none</option>
            <option value="text">normal</option>
          </select>
        </label>
        <label>Box {{ opts.size }}px <input type="range" min="56" max="130" v-model.number="opts.size" /></label>
      </div>
    </section>

    <section class="card play">
      <div class="row">
        <button class="pill primary" @click="say">🔊 Say the word</button>
        <button class="pill" @click="showWord = !showWord">{{ showWord ? word : 'Show word (adult)' }}</button>
        <span class="muted">Word {{ (wi % words.length) + 1 }} / {{ words.length }} · slips {{ slips }}</span>
      </div>

      <div class="boxes" :style="{ '--s': opts.size + 'px' }">
        <div v-for="(b, i) in boxes" :key="word + i" class="box" :class="b.state">
          <input
            :ref="(el) => (inputs[i] = el)"
            type="text"
            :inputmode="opts.keyboard === 'none' ? 'none' : 'text'"
            autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"
            :placeholder="hintFor(i)"
            :readonly="done"
            @input="onInput(i, $event)"
          />
        </div>
      </div>

      <div class="row">
        <button v-if="opts.feedback === 'end' && !done" class="pill primary" @click="check">Done ✓</button>
        <button class="pill" @click="reset">Clear</button>
        <button class="pill" @click="nextWord">Next word →</button>
      </div>

      <p v-if="done" class="result">
        <span class="stars-text"><i>{{ '★'.repeat(stars) }}</i>{{ '★'.repeat(3 - stars) }}</span>
        {{ praise }} <b>{{ word }}</b>
      </p>
      <p class="muted legend">green = right · amber = right letter, case fixed · red = wrong</p>
    </section>

    <section class="card">
      <h2>Raw Scribble output</h2>
      <p class="muted">Latest first. Look for Chinese characters, full-width letters, merged letters or spaces.</p>
      <table>
        <tr v-for="(l, k) in log" :key="k"><td>{{ l.t }}</td><td>box {{ l.i + 1 }}</td><td class="raw">"{{ l.raw }}"</td><td class="muted">{{ l.codes }}</td></tr>
      </table>
    </section>
  </main>
</template>

<style scoped>
.spell { max-width: 1000px; margin: 0 auto; padding: 16px max(3vw, 16px) 48px; display: grid; gap: 16px }
h1 { color: var(--green); margin: 8px 0 0; font-size: 26px }
h2 { margin: 0 0 6px; font-size: 20px }
.controls label { display: flex; flex-direction: column; gap: 4px; font-size: 14px; color: var(--soft) }
.controls input:not([type=range]), .controls select {
  font: inherit; color: var(--ink); background: var(--field); border: 2px solid var(--line); border-radius: 10px; padding: 6px 10px; min-height: 44px;
}
.play { display: grid; gap: 18px }
.boxes { display: flex; flex-wrap: wrap; gap: 10px }
.box {
  width: var(--s); height: calc(var(--s) * 1.15); border-radius: 10px; border: 3px solid var(--line); background: var(--paper);
  /* four-line guide: top, dashed middle, baseline, descender */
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
}
.box input::placeholder { color: #22302a; opacity: .18 }
.box.ok { border-color: var(--green); background-color: #e7f5ec }
.box.case { border-color: var(--star); background-color: #fff2dc }
.box.wrong { border-color: var(--red); background-color: #fbe4e1; animation: shake .3s }
.box.spare { opacity: .5 }
@keyframes shake { 25% { transform: translateX(-5px) } 75% { transform: translateX(5px) } }
.result { font-size: 22px; margin: 0 }
.legend { font-size: 14px; margin: 0 }
table { border-collapse: collapse; width: 100%; font-size: 14px }
td { padding: 4px 8px; border-bottom: 1px solid var(--line) }
.raw { font-size: 20px }
</style>
