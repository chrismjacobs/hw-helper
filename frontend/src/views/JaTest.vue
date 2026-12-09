<script setup>
// Trial page for Japanese stroke data (AnimCJK): does Hanzi Writer judge kana and kanji fairly
// on the iPad? Try each character in 看 / 描 / 寫, then copy the results log.
import { computed, ref } from 'vue'
import WordBoard from '../components/WordBoard.vue'
import * as snd from '../lib/sound.js'

const KANA = [...'あぬめつじゅっはだしみちくをふ']
const KANJI = [...'日石足大人車小下王馬国']
const TW = {
  same: { label: '你會寫 ✓ Same as Chinese', cls: 'ok', tip: 'Same strokes and order as in Taiwan.' },
  order: { label: '筆順不同 Order differs', cls: 'warn', tip: 'Same shape, but Japan writes the strokes in a different order. Watch first!' },
  count: { label: '筆畫不同 Stroke count differs', cls: 'warn', tip: 'A part is written with a different number of strokes (艹 3, 辶 3 in Japan).' },
  shape: { label: '字形略不同 Looks a little different', cls: 'warn', tip: 'Same order, but the Japanese shape is a little different.' },
  new: { label: '新字 Japanese form', cls: '', tip: 'Not written this way in Taiwan (e.g. 国 for 國).' },
}

const char = ref('あ')
const custom = ref('')
const strictness = ref('normal')
const data = ref(null)
const msg = ref('Pick a character, then 看 Watch, 描 Trace or 寫 Write.')
const strokes = ref({ done: 0, total: 0 })
const log = ref([])
const board = ref(null)
const copied = ref(false)

const settings = computed(() => ({
  colors: { stroke: '#e8770e', outline: '#d9d3c4', drawing: '#2f7d5a', paper: '#fffdf6', highlight: '#ff9a1f' },
  strictness: strictness.value,
  hint_after_misses: 3,
  write_mode: { faint_outline: false },
}))
const tw = computed(() => (data.value?.tw ? TW[data.value.tw] : null))

const cache = new Map()
function loader(c) {
  if (!cache.has(c)) {
    cache.set(c, fetch(`/api/strokes/${encodeURIComponent(c)}?lang=ja`).then((r) => {
      if (!r.ok) { cache.delete(c); throw new Error('no data') }
      return r.json()
    }))
  }
  return cache.get(c).then((d) => {
    if (c === char.value) { data.value = d; strokes.value = { done: 0, total: d.strokes.length } }
    return d
  })
}

function pick(c) {
  if (!c || c === char.value) return
  board.value?.cancel()
  data.value = null
  char.value = c
  msg.value = 'Pick 看 Watch, 描 Trace or 寫 Write.'
  loader(c).catch(() => { msg.value = `No Japanese stroke data for ${c}.` })
}
loader(char.value).catch(() => { msg.value = 'No stroke data. Run scripts/build_strokes_ja.py on the server.' })

function useCustom() {
  const c = [...custom.value.trim()][0]
  if (c) pick(c)
  custom.value = ''
}

let started = 0
function watch() {
  msg.value = 'Watch the strokes. 看筆順！'
  board.value.watchAll(() => { msg.value = 'Now try 描 Trace.' })
}

function quiz(mode) {
  const memory = mode === 'write'
  const c = char.value
  strokes.value.done = 0
  started = performance.now()
  let misses = 0
  const missedOn = []
  msg.value = memory ? 'Write it from memory. 憑記憶寫。' : 'Trace inside the grey shape. 照著描。'
  board.value.quiz({
    memory,
    onCorrect: () => { snd.ding(); strokes.value.done += 1 },
    onMistake: (d) => {
      snd.oops()
      misses += 1
      missedOn.push(d.strokeNum + 1)
      msg.value = `Not accepted (stroke ${d.strokeNum + 1}). Try again.`
    },
    onComplete: () => {
      snd.next()
      msg.value = misses ? `Done with ${misses} rejected stroke${misses > 1 ? 's' : ''}.` : 'Perfect! Every stroke accepted.'
      log.value.unshift({ c, mode, strictness: strictness.value, strokes: strokes.value.total, misses,
        missedOn: [...new Set(missedOn)].join(','), secs: Math.round((performance.now() - started) / 1000), felt: '' })
    },
  })
}

function feel(row, v) { row.felt = row.felt === v ? '' : v }

const report = computed(() => log.value.map((r) =>
  `${r.c}\t${r.mode}\t${r.strictness}\t${r.strokes} strokes\t${r.misses} rejected${r.missedOn ? ` (stroke ${r.missedOn})` : ''}${r.felt ? `\t${r.felt}` : ''}`).join('\n'))

async function copy() {
  try { await navigator.clipboard.writeText(report.value); copied.value = true; setTimeout(() => { copied.value = false }, 1500) } catch { /* show text instead */ }
}
</script>

<template>
  <div class="admin jatest" lang="ja">
    <h1>日本語 stroke test <span class="muted small">かな・漢字</span></h1>
    <p class="muted">Trial of Japanese stroke data before building Japanese sets. Try each character with the Pencil,
      then mark whether the judging felt fair and copy the results.</p>

    <div class="chips">
      <span class="muted">かな</span>
      <button v-for="c in KANA" :key="c" class="chip" :class="{ on: c === char }" @click="pick(c)">{{ c }}</button>
    </div>
    <div class="chips">
      <span class="muted">漢字</span>
      <button v-for="c in KANJI" :key="c" class="chip" :class="{ on: c === char }" @click="pick(c)">{{ c }}</button>
      <input v-model="custom" class="one" maxlength="2" placeholder="他" aria-label="Any character" @keyup.enter="useCustom" />
      <button class="pill small" @click="useCustom">Try</button>
    </div>

    <div class="row top">
      <button class="pill" :disabled="!data" @click="watch">看 Watch</button>
      <button class="pill" :disabled="!data" @click="quiz('trace')">描 Trace</button>
      <button class="pill primary" :disabled="!data" @click="quiz('write')">寫 Write</button>
      <label class="inline">Strictness
        <select v-model="strictness">
          <option value="gentle">Gentle 1.3</option>
          <option value="normal">Normal 1.0</option>
          <option value="test">Test 0.75</option>
        </select>
      </label>
    </div>

    <div class="info row">
      <span class="badge">{{ strokes.done }} / {{ strokes.total }} strokes</span>
      <span v-if="tw" class="badge" :class="tw.cls" :title="tw.tip">{{ tw.label }}</span>
      <span v-if="tw" class="muted small">{{ tw.tip }}</span>
    </div>
    <p class="msg" aria-live="polite">{{ msg }}</p>

    <WordBoard :key="char + strictness" ref="board" :chars="[char]" :settings="settings" :loader="loader" :max-size="420" />

    <h2>Results</h2>
    <p v-if="!log.length" class="muted">Nothing yet.</p>
    <table v-else>
      <thead><tr><th></th><th>Mode</th><th>Strictness</th><th>Rejected</th><th>Felt…</th></tr></thead>
      <tbody>
        <tr v-for="(r, i) in log" :key="i">
          <td class="big">{{ r.c }}</td>
          <td>{{ r.mode }}</td>
          <td>{{ r.strictness }}</td>
          <td>{{ r.misses }} / {{ r.strokes }}<span v-if="r.missedOn" class="muted"> (stroke {{ r.missedOn }})</span></td>
          <td class="row">
            <button class="pill small" :class="{ primary: r.felt === 'fair' }" @click="feel(r, 'fair')">Fair</button>
            <button class="pill small" :class="{ primary: r.felt === 'too strict' }" @click="feel(r, 'too strict')">Too strict</button>
            <button class="pill small" :class="{ primary: r.felt === 'too lenient' }" @click="feel(r, 'too lenient')">Too lenient</button>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="log.length" class="row copy">
      <button class="pill" @click="copy">{{ copied ? 'Copied ✓' : 'Copy results' }}</button>
      <button class="pill small danger" @click="log = []">Clear</button>
    </div>
    <textarea v-if="log.length" class="report" readonly :value="report" rows="5"></textarea>
    <p class="muted small">Stroke data: AnimCJK (Arphic Public License / LGPL). 漢字 badges compare with AnimCJK's Taiwan data.</p>
  </div>
</template>

<style scoped>
.jatest { font-family: Fredoka, "Klee One", "Hiragino Mincho ProN", "Hiragino Sans", system-ui, sans-serif }
.small { font-size: 14px }
.chips { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-bottom: 8px }
.chip { min-width: 48px; min-height: 48px; font-size: 26px; border-radius: 12px; background: var(--card); box-shadow: 0 3px 0 var(--line) }
.chip.on { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
.one { width: 64px; font-size: 22px; text-align: center }
.top { margin: 12px 0 8px }
.inline { flex-direction: row !important; align-items: center }
.info { margin-bottom: 4px }
.badge.warn { background: var(--star); color: #fff }
.msg { min-height: 1.6em; font-size: 18px; margin: 4px 0 10px }
.big { font-size: 28px }
.copy { margin-top: 10px }
.report { width: 100%; margin-top: 8px; font: 14px/1.4 ui-monospace, monospace }
</style>
