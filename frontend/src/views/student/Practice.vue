<script setup>
// 看 Watch · 描 Trace · 寫 Write for one set, in character mode or word mode (ported from prototype/index.html).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WordBoard from '../../components/WordBoard.vue'
import ModeSteps from '../../components/ModeSteps.vue'
import StarBar from '../../components/StarBar.vue'
import Zhuyin from '../../components/Zhuyin.vue'
import { offline, bestFor, recordAttempt } from '../../lib/offline.js'
import { starsFor } from '../../lib/util.js'
import * as snd from '../../lib/sound.js'
import { speakWith, stopSpeaking } from '../../lib/voices.js'
import { preloadSetWords } from '../../lib/clips.js'

// Say a 詞語 (recorded clip if there is one, else the iPad's Taiwan voice), a little slower.
function sayWord(text) { if (text) speakWith('zh', text, { lang: 'zh-TW', slower: true }) }
onBeforeUnmount(stopSpeaking)

const props = defineProps({ setId: { type: String, required: true } })
const router = useRouter()
const route = useRoute()

const set = computed(() => offline.bundle?.sets.find((s) => String(s.id) === props.setId))
watch(set, preloadSetWords, { immediate: true }) // 🔊 plays at the first tap
const testOnly = computed(() => !!offline.bundle?.settings?.test_only)
// Test mode: no faint outline, whatever the other settings say. Stroke hints still follow
// hint_after_misses, so a child who is stuck on one stroke can get past it (slips still count).
const settings = computed(() => {
  const s = offline.bundle?.settings
  if (!s || !s.test_only) return s
  return { ...s, write_mode: { ...s.write_mode, faint_outline: false } }
})
const startMode = () => (testOnly.value ? 'write' : 'watch')
const items = computed(() => set.value?.items || [])

const memKey = `practice:${props.setId}`
const saved = JSON.parse(localStorage.getItem(memKey) || '{}')
const view = ref(saved.view === 'word' ? 'word' : 'char')
const idx = ref(Number.isInteger(saved.idx) ? saved.idx : 0)
const wi = ref(0)
const mode = ref(startMode())
const msg = ref('')
const bad = ref(false)
const done = ref(0)
const total = ref(1)
const finished = ref(false)
const board = ref(null)
const strip = ref(null)
let started = 0

const item = computed(() => items.value[Math.min(idx.value, items.value.length - 1)])
const word = computed(() => item.value?.words[wi.value])
const chars = computed(() => (view.value === 'char' ? [item.value.char] : [...word.value.word]))
const target = computed(() => (view.value === 'char'
  ? { type: 'item', id: item.value.id } : { type: 'word', id: word.value.id }))
const targetKey = computed(() => `${target.value.type}:${target.value.id}`)
const stars = computed(() => bestFor(targetKey.value))
const strokeCount = computed(() => chars.value.reduce((a, c) => a + (offline.bundle.strokes[c]?.strokes.length || 0), 0))
const notices = computed(() => [...new Set(chars.value)].map((c) => offline.bundle.notices?.[c]).filter(Boolean))
const writeLocked = computed(() => {
  if (testOnly.value || !settings.value?.unlock_write_after_trace) return false
  const b = offline.best[targetKey.value] || {}
  return !(b.trace >= 1 || b.write >= 1)
})
const showMeaning = computed(() => mode.value !== 'write' || finished.value || settings.value?.write_mode?.show_meaning !== false)
const hideAnswer = computed(() => mode.value === 'write' && !finished.value)

const totals = computed(() => {
  let got = 0
  let max = 0
  for (const it of items.value) {
    if (view.value === 'char') { got += bestFor(`item:${it.id}`); max += 3 } else {
      for (const w of it.words) { got += bestFor(`word:${w.id}`); max += 3 }
    }
  }
  return { got, max }
})

function tileStars(it) {
  if (view.value === 'char') return bestFor(`item:${it.id}`)
  return it.words.length ? Math.min(...it.words.map((w) => bestFor(`word:${w.id}`))) : 0
}

function say(t, isBad = false) { msg.value = t; bad.value = isBad }

const loader = (c) => {
  const d = offline.bundle?.strokes?.[c]
  if (d) return Promise.resolve(d)
  return fetch(`/api/strokes/${encodeURIComponent(c)}`).then((r) => {
    if (!r.ok) throw new Error('no stroke data')
    return r.json()
  })
}

function persist() {
  localStorage.setItem(memKey, JSON.stringify({ view: view.value, idx: idx.value }))
}

// 寫 a word with word_strictness 'char': slips per character of the last attempt. On Again, the
// characters within the 3-star slips stay and only the others are written again.
let charSlips = null
const keepGood = computed(() => settings.value?.word_strictness !== 'word')
function goodChars() {
  const three = settings.value?.stars?.three ?? 0
  return (charSlips || []).map((v, k) => (v <= three ? k : -1)).filter((k) => k >= 0)
}
// After a finished 寫 of a word: how many (yellow) characters Again would ask for; 0 = whole word.
const redoCount = ref(0)

async function setMode(m, again = false) {
  if (testOnly.value) m = 'write'
  if (m === 'write' && writeLocked.value) return
  let keep = []
  if (again && m === 'write' && keepGood.value && charSlips && chars.value.length > 1) keep = goodChars()
  if (keep.length >= chars.value.length) keep = []
  if (!keep.length) charSlips = null
  mode.value = m
  finished.value = false
  done.value = 0
  const strokesOf = (c) => offline.bundle.strokes[c]?.strokes.length || 0
  total.value = Math.max(1, strokeCount.value)
  done.value = keep.reduce((a, k) => a + strokesOf(chars.value[k]), 0)
  started = performance.now()
  await nextTick()
  const b = board.value
  if (!b) return
  const multi = chars.value.length > 1
  if (m === 'watch') {
    say('Watch the order of the strokes. 看筆順！')
    b.watchAll(() => {
      say('Now tap 描 and trace it with your pen. 換你描描看！')
      recordAttempt({ targetType: target.value.type, targetId: target.value.id, mode: 'watch', mistakes: 0, stars: 0, durationMs: performance.now() - started })
    })
    return
  }
  const memory = m === 'write'
  // 聽音寫詞語: hear the word when writing it from memory (not again when only the slips are redone).
  if (memory && view.value === 'word' && !keep.length) sayWord(word.value?.word)
  say(keep.length ? 'Your good characters stay. Just write the others again. 寫得好的字留著，再寫其他的！'
    : memory
      ? (multi ? 'Write the whole word from its sound. 聽音寫詞語！' : 'No outline this time. Write it from memory! 憑記憶寫寫看！')
      : 'Trace each stroke in order, inside the grey shape. 照著描。')
  b.quiz({
    memory,
    keep,
    onCorrect: () => { snd.ding(); done.value += 1 },
    onMistake: (d) => {
      snd.oops()
      say(settings.value.hint_after_misses && d.mistakesOnStroke >= settings.value.hint_after_misses
        ? 'Look, a hint is flashing. Follow the orange stroke. 照著橘色的筆畫寫。'
        : 'Not that stroke yet, try again. 再試一次！', true)
    },
    onCharDone: () => { snd.next(); say('Good! Next character. 下一個字！') },
    onComplete: (mistakes, perChar) => finish(memory, mistakes, perChar),
  })
}

async function finish(memory, mistakes, perChar) {
  const n = chars.value.length
  // Kept characters count with the slips they were written with.
  if (memory && charSlips) mistakes = perChar.reduce((a, v, k) => a + (v ?? charSlips[k]), 0)
  if (memory) charSlips = perChar.map((v, k) => v ?? charSlips?.[k] ?? 0)
  const earned = starsFor(memory ? 'write' : 'trace', mistakes, n, settings.value)
  const redoSome = memory && keepGood.value && n > 1 && earned < 3 && goodChars().length > 0
  redoCount.value = redoSome ? n - goodChars().length : 0
  finished.value = true
  if (!memory) {
    say(mistakes === 0 ? 'Perfect tracing! 太棒了！ Try 寫 from memory for more stars.' : 'Done! 完成了！ Now try 寫 from memory.')
  } else {
    say(earned === 3 ? 'Perfect from memory! 太棒了！ Perfect!'
      : earned === 2 ? `Great job! 很不錯！ Only ${mistakes} slip${mistakes > 1 ? 's' : ''}.`
        : 'You finished it! 再加油！ Try again for more stars.')
    if (redoSome) msg.value += ' Green ones stay. Tap ↺ Again under the boxes to write the yellow ones again. 綠色的字留著，按「↺ Again」再寫黃色的字。'
  }
  snd.fanfare()
  board.value?.burst(earned)
  await recordAttempt({ targetType: target.value.type, targetId: target.value.id, mode: memory ? 'write' : 'trace', mistakes, stars: earned, durationMs: performance.now() - started })
}

function go(i, w = 0) {
  board.value?.cancel()
  idx.value = i
  wi.value = w
  persist()
}
function nextTarget() {
  if (view.value === 'word' && wi.value < item.value.words.length - 1) go(idx.value, wi.value + 1)
  else go((idx.value + 1) % items.value.length)
}
function setView(v) {
  board.value?.cancel()
  view.value = v
  wi.value = 0
  persist()
}

// Start in 看 (or 寫 in test mode) each time the target changes (the board is re-created via :key).
watch(targetKey, async () => {
  await nextTick()
  setMode(startMode())
  document.querySelector('.tile[aria-current=true]')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
})

onMounted(() => {
  if (!set.value) { router.replace('/'); return }
  // Opened from a 生字 tapped in the 課文 (?item=<id>): start on that character.
  const from = items.value.findIndex((it) => String(it.id) === route.query.item)
  if (from >= 0) { idx.value = from; view.value = 'char'; persist() }
  if (idx.value >= items.value.length) idx.value = 0
  setMode(startMode())
})

// A parent switched test mode on or off (e.g. a settings sync arrived): restart the current target.
watch(testOnly, () => { board.value?.cancel(); setMode(startMode()) })

function maskWord(w) {
  return [...w.word].map((c) => ({ c, target: c === item.value.char }))
}
</script>

<template>
  <div v-if="set && item" class="practice">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <h1 class="zh">{{ set.title }}</h1>
        <router-link v-if="set.reading" :to="`/reading/${set.id}`" class="pill zh">📖 課文</router-link>
        <router-link :to="`/test/${set.id}`" class="pill zh">📝 測驗</router-link>
      </div>
      <div class="hr">
        <div class="tabs zh" role="group" aria-label="模式">
          <button class="tab" :aria-pressed="view === 'char'" @click="setView('char')">單字</button>
          <button class="tab" :aria-pressed="view === 'word'" @click="setView('word')">詞語</button>
        </div>
        <div class="total" aria-live="polite">⭐ <b>{{ totals.got }}</b> / {{ totals.max }}</div>
      </div>
    </header>

    <nav ref="strip" class="strip zh" aria-label="生字">
      <button v-for="(it, i) in items" :key="it.id" class="tile" :aria-current="i === idx" :aria-label="`${it.zhuyin} ${it.meaning}`" @click="go(i)">
        <span class="c"><Zhuyin :syl="it.zhuyin" :size="18" /></span>
        <span class="s stars-text"><i>{{ '★'.repeat(tileStars(it)) }}</i>{{ '★'.repeat(3 - tileStars(it)) }}</span>
      </button>
    </nav>

    <main :class="{ lefty: settings?.handedness === 'left' }">
      <div class="writing">
        <div class="stage zh">{{ mode === 'watch' ? '看一看 · Watch' : mode === 'trace' ? '描一描 · Trace' : testOnly ? '測驗 · Test' : '寫一寫 · From memory' }}</div>
        <WordBoard ref="board" :key="targetKey" :chars="chars" :settings="settings" :loader="loader" />
        <!-- Only once every character is written: keep going after a slip, there is another chance at the end. -->
        <div v-if="finished && mode !== 'watch'" class="again-row">
          <button class="pill again" :class="{ primary: redoCount > 0 }" @click="snd.tick(); board?.cancel(); setMode(mode, true)">
            ↺ Again<template v-if="redoCount > 0"> · 再寫黃色的字</template>
          </button>
          <span v-if="redoCount > 0" class="again-note zh">
            <i class="sw good"></i> 留著 kept · <i class="sw slip"></i> 再寫一次 write again
          </span>
        </div>
      </div>

      <section class="coach" aria-label="說明">
        <div class="who">
          <template v-if="view === 'char'">
            <Zhuyin :syl="item.zhuyin" :size="30" class="zy" />
            <div>
              <div v-if="showMeaning" class="mean">{{ item.meaning }}</div>
              <div class="count">{{ strokeCount }} strokes · {{ strokeCount }} 畫</div>
            </div>
          </template>
          <template v-else>
            <button class="pill hear" aria-label="Hear the word 聽" @click="sayWord(word.word)">🔊</button>
            <div class="zyrow"><Zhuyin v-for="(z, i) in word.zhuyin" :key="i" :syl="z" :size="28" /></div>
            <div>
              <div v-if="showMeaning" class="mean">{{ word.meaning }}</div>
              <div class="count">{{ chars.length }} characters · {{ chars.length }} 個字</div>
            </div>
          </template>
        </div>
        <p v-for="(n, i) in notices" :key="i" class="notice zh">🇹🇼 {{ n }}</p>

        <ModeSteps :mode="mode" :write-locked="writeLocked" :test-only="testOnly" @select="(m) => { snd.tick(); board?.cancel(); setMode(m) }" />
        <div class="bar" aria-hidden="true"><i :style="{ width: (mode === 'watch' ? 0 : done / total * 100) + '%' }"></i></div>
        <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
        <StarBar :stars="stars" />

        <div class="words zh">
          <template v-if="view === 'char'">
            <div v-for="w in item.words" :key="w.id" class="word">
              <button class="pill hear small-hear" aria-label="Hear the word 聽" @click="sayWord(w.word)">🔊</button>
              <div class="w"><span v-for="(x, i) in maskWord(w)" :key="i"><b v-if="x.target && hideAnswer" class="q">？</b><b v-else-if="x.target">{{ x.c }}</b><template v-else>{{ x.c }}</template></span></div>
              <div><div class="p">{{ w.zhuyin.join(' ') }}</div><div class="t">{{ w.meaning }}</div></div>
            </div>
          </template>
          <template v-else>
            <button v-for="(w, i) in item.words" :key="w.id" class="word" :aria-current="i === wi" @click="go(idx, i)">
              <div><div class="p big">{{ w.zhuyin.join(' ') }}</div><div class="t">{{ w.meaning }}</div></div>
              <span class="ws stars-text"><i>{{ '★'.repeat(bestFor(`word:${w.id}`)) }}</i>{{ '★'.repeat(3 - bestFor(`word:${w.id}`)) }}</span>
            </button>
          </template>
        </div>
        <div class="row">
          <button class="pill" @click="board?.cancel(); setMode(mode)">↺ Start over</button>
          <button class="pill primary" @click="nextTarget">Next →</button>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.practice { -webkit-user-select: none; user-select: none }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(24px, 3.6vw, 36px); line-height: 1.05; color: var(--green) }
.hr { display: flex; gap: 10px; align-items: center; flex-wrap: wrap }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line) }
.tab { padding: 8px 18px; min-height: 44px; border-radius: 999px; font-size: 20px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
.total { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 18px; background: var(--card); padding: 8px 16px; min-height: 44px; border-radius: 999px; box-shadow: 0 2px 0 var(--line) }
.total b { color: var(--star); font-size: 22px }
.strip { display: flex; gap: 10px; overflow-x: auto; padding: 8px max(4vw, 16px) 14px; scroll-snap-type: x proximity }
.tile { flex: none; scroll-snap-align: start; min-width: 72px; min-height: 84px; padding: 8px 12px 4px; border-radius: 16px; background: var(--card); box-shadow: 0 3px 0 var(--line); display: flex; flex-direction: column; align-items: center; justify-content: space-between }
.tile .s { font-size: 13px }
.tile[aria-current=true] { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
main { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(280px, 1fr); gap: clamp(16px, 3vw, 36px); padding: 8px max(4vw, 16px) 24px; align-items: start; max-width: 1240px; margin: 0 auto }
.stage { display: inline-block; margin-bottom: 10px; font-size: 15px; color: var(--soft); background: var(--card); padding: 4px 12px; border-radius: 999px }
.coach { display: flex; flex-direction: column; gap: 16px }
.who { display: flex; align-items: center; gap: 16px }
.zy { color: var(--green) }
.zyrow { display: flex; gap: 6px; color: var(--green) }
.mean { font-size: clamp(24px, 3vw, 36px); line-height: 1.1; font-weight: 600 }
.count { color: var(--soft); font-size: 16px }
.notice { margin: 0; font-size: 15px; background: var(--card); border-radius: 12px; padding: 8px 12px; border-left: 5px solid var(--stroke) }
.msg { min-height: 56px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.bar { height: 12px; background: var(--line); border-radius: 99px; overflow: hidden }
.bar i { display: block; height: 100%; background: var(--green); border-radius: 99px; transition: width .25s }
.words { display: grid; gap: 10px }
.word { display: flex; align-items: center; gap: 14px; background: var(--card); border-radius: 14px; padding: 10px 14px; text-align: left; width: 100% }
button.word { box-shadow: 0 3px 0 var(--line); min-height: 64px }
button.word[aria-current=true] { outline: 3px solid var(--green) }
.w { font-size: 34px; line-height: 1.1; white-space: nowrap }
.w b { color: var(--red); font-weight: 400 }
.w b.q { display: inline-block; width: 1em; text-align: center; border-bottom: 3px dashed var(--red) }
.p { font-size: 15px; color: var(--soft) }
.p.big { font-size: 18px; color: var(--ink) }
.t { font-size: 16px }
.ws { margin-left: auto }
.again-row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; justify-content: center; margin-top: 16px }
.again { min-height: 56px; font-size: 20px; padding: 0 24px }
.again-note { color: var(--soft); font-size: 15px; display: flex; align-items: center; gap: 6px }
.sw { display: inline-block; width: 16px; height: 16px; border-radius: 4px }
.sw.good { background: rgba(76, 175, 80, .35); border: 2px solid #3a9b4f }
.sw.slip { background: rgba(255, 200, 0, .4); border: 2px solid #e0a800 }
.hear { min-width: 56px; min-height: 56px; font-size: 26px; padding: 0; flex: none }
.hear.small-hear { min-width: 44px; min-height: 44px; font-size: 20px }
/* Left-handed: mirror the layout so the writing hand does not cover the coach panel. */
main.lefty { grid-template-columns: minmax(280px, 1fr) minmax(0, 1.25fr) }
main.lefty .writing { order: 2 }
@media (max-width: 820px) {
  main, main.lefty { grid-template-columns: minmax(0, 1fr) }
  main.lefty .writing { order: 0 }
}
</style>
