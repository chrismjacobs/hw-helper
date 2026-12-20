<script setup>
// Japanese set: おはなし Story (vertical, furigana, tap to hear), かく Write (看/描/寫 per kanji or kana
// word, Japanese stroke order) and よむ Read (pick the kana reading of each kanji).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WordBoard from '../../components/WordBoard.vue'
import StarBar from '../../components/StarBar.vue'
import { offline, bestFor, bestOf, recordAttempt } from '../../lib/offline.js'
import { canSpeak, stopSpeaking } from '../../lib/voices.js'
import { TW, hasKanji, kanaText, markSegments, readingChoices, rubySegments, shuffle, speakJa, spokenAt } from '../../lib/japanese.js'
import { starsFor } from '../../lib/util.js'
import * as snd from '../../lib/sound.js'
import { preloadSetWords } from '../../lib/clips.js'

const props = defineProps({ setId: { type: String, required: true } })
const router = useRouter()
const route = useRoute()

const set = computed(() => offline.bundle?.sets.find((s) => String(s.id) === props.setId))
watch(set, preloadSetWords, { immediate: true }) // 🔊 plays at the first tap
const items = computed(() => set.value?.items || [])
const settings = computed(() => offline.bundle?.settings)
const testOnly = computed(() => !!settings.value?.test_only)
const readItems = computed(() => items.value.filter((it) => hasKanji(it.char) && it.zhuyin))

const TABS = [
  { id: 'story', label: 'おはなし Story' },
  { id: 'write', label: 'かく Write' },
  { id: 'read', label: 'よむ Read' },
]
const tabs = computed(() => TABS.filter((t) => (t.id !== 'story' || set.value?.reading) && (t.id !== 'read' || readItems.value.length)))
const memKey = `ja:${props.setId}`
const saved = JSON.parse(localStorage.getItem(memKey) || '{}')
const tab = ref(route.query.tab || saved.tab || 'write')
const idx = ref(Number.isInteger(saved.idx) ? saved.idx : 0)
watch([tab, idx], () => localStorage.setItem(memKey, JSON.stringify({ tab: tab.value, idx: idx.value })))

const msg = ref('')
const bad = ref(false)
function say(t, isBad = false) { msg.value = t; bad.value = isBad }

// ---- おはなし Story ---------------------------------------------------------------------------
const furigana = ref(true)
const active = ref(null)
const paras = computed(() => (set.value?.reading?.paragraphs || []).map((p, n) => ({ n, segs: markSegments(p.text, items.value) })))
const titleSegs = computed(() => rubySegments(set.value?.reading?.title || ''))
let reading = 0

function hear(segs, i) {
  if (!/[\p{L}\p{N}]/u.test(segs[i].t)) return // spaces and punctuation
  stopReading() // not just stopSpeaking: a paragraph being read would carry on to the next one
  speakJa(spokenAt(segs, i), { slower: true })
}
function readPara(n, chain = false) {
  const r = ++reading
  stopSpeaking()
  active.value = n
  speakJa(kanaText(set.value.reading.paragraphs[n].text), {
    onend: () => {
      if (r !== reading) return
      if (chain && n + 1 < paras.value.length) readPara(n + 1, true)
      else active.value = null
    },
  })
}
function stopReading() { reading++; stopSpeaking(); active.value = null }

// ---- かく Write --------------------------------------------------------------------------------
const item = computed(() => items.value[Math.min(idx.value, items.value.length - 1)])
const chars = computed(() => [...(item.value?.char || '')])
const board = ref(null)
const mode = ref('')
const finished = ref(false)
const earned = ref(0)
const done = ref(0)
let started = 0

const tws = computed(() => chars.value.filter((c) => hasKanji(c)).map((c) => ({ c, tw: offline.bundle?.strokes_ja?.[c]?.tw }))
  .filter((x) => x.tw && TW[x.tw]))
const allKnown = computed(() => tws.value.length > 0 && tws.value.length === chars.value.length && tws.value.every((x) => x.tw === 'same'))
const strokeCount = computed(() => chars.value.reduce((a, c) => a + (offline.bundle?.strokes_ja?.[c]?.strokes.length || 0), 0))

const loader = (c) => {
  const d = offline.bundle?.strokes_ja?.[c]
  if (d) return Promise.resolve(d)
  return fetch(`/api/strokes/${encodeURIComponent(c)}?lang=ja`).then((r) => {
    if (!r.ok) throw new Error('no stroke data')
    return r.json()
  })
}

function sayWord() { if (item.value) speakJa(item.value.zhuyin || item.value.char, { slower: true }) }

function intro() {
  board.value?.cancel()
  mode.value = ''
  finished.value = false
  if (!item.value) return
  if (testOnly.value) { say('Write it from memory. 憑記憶寫。'); return }
  say(allKnown.value ? '你已經會寫了！ You already know these strokes: try 寫 Write.'
    : tws.value.some((x) => x.tw !== 'same' && x.tw !== 'new') ? '日本的筆順不一樣，先看看！ Japan writes this differently: tap 看 Watch first.'
      : 'Tap 看 Watch to see the strokes. 先看筆順。')
}
watch([item, tab], () => { if (tab.value === 'write') nextTick(intro) })

async function setMode(m) {
  if (testOnly.value) m = 'write'
  mode.value = m
  finished.value = false
  done.value = 0
  started = performance.now()
  await nextTick()
  const b = board.value
  if (!b) return
  if (m === 'watch') {
    say('Watch the order of the strokes. 看筆順！')
    b.watchAll(() => {
      say('Now tap 描 and trace it. 換你描描看！')
      recordAttempt({ targetType: 'item', targetId: item.value.id, mode: 'watch', mistakes: 0, stars: 0, durationMs: performance.now() - started })
    })
    return
  }
  const memory = m === 'write'
  say(memory ? 'Write it from memory. 憑記憶寫寫看！' : 'Trace each stroke in order. 照著描。')
  b.quiz({
    memory,
    onCorrect: () => { snd.ding(); done.value += 1 },
    onMistake: (d) => {
      snd.oops()
      say(settings.value.hint_after_misses && d.mistakesOnStroke >= settings.value.hint_after_misses
        ? 'Look, a hint is flashing. Follow the orange stroke. 照著橘色的筆畫寫。'
        : 'Not that stroke yet, try again. 再試一次！', true)
    },
    onCharDone: () => { snd.next(); say('Good! Next one. 下一個！') },
    onComplete: (mistakes) => finishWrite(memory, mistakes),
  })
}

async function finishWrite(memory, mistakes) {
  earned.value = starsFor(memory ? 'write' : 'trace', mistakes, chars.value.length, settings.value)
  finished.value = true
  bad.value = false
  if (memory) { snd.fanfare(); board.value?.burst(earned.value) } else snd.next()
  say(!memory ? 'Done! 完成了！ Now try 寫 from memory.'
    : earned.value === 3 ? 'すごい！ 太棒了！ Perfect!'
      : earned.value === 2 ? `Great job! 很不錯！ Only ${mistakes} slip${mistakes > 1 ? 's' : ''}.`
        : 'You finished it! 再加油！')
  sayWord()
  await recordAttempt({ targetType: 'item', targetId: item.value.id, mode: memory ? 'write' : 'trace', mistakes, stars: earned.value, durationMs: performance.now() - started })
}

function go(d) {
  stopSpeaking()
  idx.value = (idx.value + d + items.value.length) % items.value.length
}

// ---- よむ Read: pick the reading of each kanji ---------------------------------------------------
const quiz = ref([]) // items in random order
const qi = ref(0)
const choices = ref([])
const wrong = ref([])
const right = ref('')
const results = ref([]) // stars per item this round

const q = computed(() => quiz.value[qi.value])
function startRead() {
  quiz.value = shuffle(readItems.value)
  qi.value = 0
  results.value = []
  ask()
}
function ask() {
  wrong.value = []
  right.value = ''
  if (q.value) {
    choices.value = readingChoices(q.value, items.value)
    say('How do you read it? 怎麼唸？ Tap the reading.')
  }
}
async function choose(r) {
  if (right.value || wrong.value.includes(r)) return
  if (r !== q.value.zhuyin) {
    snd.oops()
    wrong.value.push(r)
    say('Not that one. Try again! 再試一次！', true)
    return
  }
  right.value = r
  snd.ding()
  const stars = [3, 2, 1][Math.min(2, wrong.value.length)]
  results.value.push(stars)
  say(wrong.value.length ? `${r}! Good. 對了！` : `${r}! すごい！ 答對了！`)
  speakJa(r, { slower: true })
  await recordAttempt({ targetType: 'item', targetId: q.value.id, mode: 'read', mistakes: wrong.value.length, stars, durationMs: 0 })
  setTimeout(() => {
    qi.value += 1
    if (q.value) ask()
    else { snd.fanfare(); say(`All done! 完成了！ ${results.value.filter((s) => s === 3).length} / ${results.value.length} right first time.`) }
  }, 1100)
}
watch(tab, (t) => { if (t === 'read') startRead(); if (t !== 'story') stopReading() })

// ---- totals -------------------------------------------------------------------------------------
const totals = computed(() => {
  let got = 0
  let max = 0
  for (const it of items.value) {
    got += bestFor(`item:${it.id}`); max += 3
    if (hasKanji(it.char) && it.zhuyin) { got += bestOf(`item:${it.id}`, 'read'); max += 3 }
  }
  return { got, max }
})

onMounted(() => {
  if (!set.value) { router.replace('/'); return }
  if (!tabs.value.some((t) => t.id === tab.value)) tab.value = 'write'
  if (testOnly.value && tab.value === 'story') tab.value = 'write'
  const want = Number(route.query.item)
  const at = items.value.findIndex((it) => it.id === want)
  if (at >= 0) { idx.value = at; tab.value = 'write' }
  if (tab.value === 'read') startRead()
  if (tab.value === 'write') nextTick(intro)
})
onBeforeUnmount(stopReading)
</script>

<template>
  <div v-if="set" class="ja" lang="ja">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <div>
          <h1>{{ set.title }}</h1>
          <div class="muted">⭐ {{ totals.got }} / {{ totals.max }}</div>
        </div>
      </div>
      <div class="tabs" role="group" aria-label="Mode">
        <button v-for="t in tabs" :key="t.id" class="tab" :aria-pressed="tab === t.id" @click="tab = t.id">{{ t.label }}</button>
      </div>
    </header>

    <!-- おはなし -->
    <main v-if="tab === 'story'" class="storywrap">
      <div class="row">
        <button v-if="canSpeak" class="pill primary" @click="active === null ? readPara(0, true) : stopReading()">
          {{ active === null ? '🔊 Read it all 全部唸' : '■ Stop' }}</button>
        <button class="pill" :aria-pressed="furigana" @click="furigana = !furigana">{{ furigana ? 'ふりがな ON' : 'ふりがな OFF' }}</button>
        <span class="muted small">Tap a word to hear it. 點一下聽讀音。 Tap a number to hear the paragraph.</span>
      </div>
      <div class="story" :class="{ norb: !furigana }">
        <h2 class="stitle"><span v-for="(s, i) in titleSegs" :key="i"><ruby v-if="s.rt !== undefined">{{ s.t }}<rt>{{ s.rt }}</rt></ruby><template v-else>{{ s.t }}</template></span></h2>
        <p v-for="p in paras" :key="p.n" class="para" :class="{ active: active === p.n }">
          <button class="num" :aria-label="`Read paragraph ${p.n + 1}`" @click="readPara(p.n)">{{ p.n + 1 }}</button>
          <span v-for="(s, i) in p.segs" :key="i" class="seg" :class="{ word: s.item }" @click="hear(p.segs, i)"><ruby v-if="s.rt !== undefined">{{ s.t }}<rt>{{ s.rt }}</rt></ruby><template v-else>{{ s.t }}</template></span>
        </p>
      </div>
    </main>

    <!-- かく -->
    <template v-else-if="tab === 'write' && item">
      <nav class="chips" aria-label="Words">
        <button v-for="(it, i) in items" :key="it.id" class="chip" :aria-current="i === idx" @click="idx = i">
          <!-- kanji: its reading (the cue anyway); kana words: a number, so the answer isn't shown -->
          <span class="jp">{{ hasKanji(it.char) ? it.zhuyin : i + 1 }}</span>
          <span class="stars-text"><i>{{ '★'.repeat(bestFor(`item:${it.id}`)) }}</i>{{ '★'.repeat(3 - bestFor(`item:${it.id}`)) }}</span>
        </button>
      </nav>
      <main>
        <section class="prompt card">
          <button v-if="canSpeak" class="pill big" @click="sayWord">🔊</button>
          <div class="cue">
            <div class="word jp">
              <template v-if="mode === 'write' && !finished">
                <span v-if="hasKanji(item.char)">{{ item.zhuyin }}</span><span v-else class="hidden">？</span>
              </template>
              <ruby v-else>{{ item.char }}<rt v-if="hasKanji(item.char)">{{ item.zhuyin }}</rt></ruby>
            </div>
            <div v-if="item.meaning" class="meaning zh">{{ item.meaning }}</div>
            <div class="row tw">
              <span v-for="x in tws" :key="x.c" class="badge" :class="TW[x.tw].cls" :title="TW[x.tw].long">{{ x.c }} {{ TW[x.tw].label }}</span>
            </div>
          </div>
          <StarBar :stars="finished ? earned : bestFor(`item:${item.id}`)" />
        </section>

        <div class="row modes" role="group" aria-label="Writing mode">
          <template v-if="!testOnly">
            <button class="pill" :class="{ primary: mode === 'watch' }" @click="setMode('watch')">看 Watch</button>
            <button class="pill" :class="{ primary: mode === 'trace' }" @click="setMode('trace')">描 Trace</button>
          </template>
          <button class="pill" :class="{ primary: mode === 'write' }" @click="setMode('write')">寫 Write</button>
          <span class="muted small">{{ done }} / {{ strokeCount }} strokes</span>
        </div>
        <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>

        <WordBoard :key="item.id" ref="board" :chars="chars" :settings="settings" :loader="loader" :max-size="460" />

        <div class="row actions">
          <button class="pill" @click="go(-1)">← Back</button>
          <span class="grow"></span>
          <button class="pill primary" @click="go(1)">Next →</button>
        </div>
      </main>
    </template>

    <!-- よむ -->
    <main v-else-if="tab === 'read'" class="readq">
      <template v-if="q">
        <div class="muted">{{ qi + 1 }} / {{ quiz.length }}</div>
        <div class="bigchar jp">{{ q.char }}</div>
        <div v-if="q.meaning" class="meaning zh">{{ q.meaning }}</div>
        <div class="row choices">
          <button v-for="c in choices" :key="c" class="choice jp" :class="{ no: wrong.includes(c), yes: right === c }"
                  :disabled="wrong.includes(c)" @click="choose(c)">{{ c }}</button>
        </div>
      </template>
      <template v-else>
        <div class="bigstars"><StarBar :stars="Math.round(results.reduce((a, s) => a + s, 0) / Math.max(1, results.length))" :size="54" /></div>
        <button class="pill primary big" @click="startRead">↺ Again 再一次</button>
      </template>
      <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
    </main>
  </div>
</template>

<style scoped>
.ja { -webkit-user-select: none; user-select: none }
.jp, .story { font-family: "Klee One", "Hiragino Mincho ProN", "Hiragino Sans", "Yu Mincho", serif }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(24px, 3.6vw, 34px); line-height: 1.05; color: var(--green) }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line); flex-wrap: wrap }
.tab { padding: 8px 16px; min-height: 44px; border-radius: 999px; font-size: 17px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
.chips { display: flex; gap: 8px; overflow-x: auto; padding: 4px max(4vw, 16px) }
.chip { flex: none; min-height: 48px; padding: 6px 14px; border-radius: 999px; background: var(--card); box-shadow: 0 3px 0 var(--line); display: inline-flex; gap: 8px; align-items: center; font-size: 20px }
.chip[aria-current=true] { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
.chip[aria-current=true] .stars-text { color: rgba(255, 255, 255, .5) }
main { padding: 8px max(4vw, 16px) 24px; max-width: 1200px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px }
.prompt { display: flex; align-items: center; gap: 20px; flex-wrap: wrap }
.big { font-size: 24px; min-height: 64px; padding: 12px 22px }
.cue { flex: 1; display: flex; align-items: center; gap: 18px; flex-wrap: wrap }
.word { font-size: 48px; line-height: 1.3 }
.word rt { font-size: 18px; color: var(--soft) }
.hidden { color: var(--line) }
.meaning { font-size: 24px; color: var(--soft) }
.tw { gap: 6px }
.badge.warn { background: var(--star); color: #fff }
.modes { align-items: center }
.msg { min-height: 52px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.grow { flex: 1 }
.small { font-size: 14px }

/* Story: vertical, right to left, furigana to the right of the kanji (<ruby> in vertical-rl). */
.storywrap { max-width: none }
.story { writing-mode: vertical-rl; width: 100%; height: calc(100vh - 230px); min-height: 360px; overflow-x: auto; overflow-y: hidden; -webkit-overflow-scrolling: touch;
  background: var(--paper); border-radius: 16px; padding: 18px; font-size: 32px; line-height: 2.1; box-shadow: 0 3px 0 var(--line) }
.story rt { font-size: .45em; color: var(--soft) }
.story.norb rt { visibility: hidden }
.stitle { font-size: 1.15em; margin: 0 0 0 .6em; color: var(--green) }
.para { margin: 0 0 0 .5em; padding: .2em 0; border-radius: 12px; transition: background .2s }
.para.active { background: rgba(255, 154, 31, .18) }
.num { writing-mode: horizontal-tb; display: inline-flex; align-items: center; justify-content: center; width: 1.3em; height: 1.3em; font-size: .6em; margin-bottom: .6em; border: 2px solid var(--word); color: var(--word); border-radius: 6px; background: var(--card); font-family: Fredoka, sans-serif }
.seg { cursor: pointer; border-radius: 6px }
.seg:active { background: rgba(47, 125, 90, .15) }
.seg.word { color: var(--word); font-weight: 600 }

/* Read quiz */
.readq { align-items: center; text-align: center }
.bigchar { font-size: 150px; line-height: 1.1; color: var(--ink) }
.choices { justify-content: center; gap: 14px }
.choice { min-width: 140px; min-height: 80px; font-size: 38px; border-radius: 18px; background: var(--card); box-shadow: 0 4px 0 var(--line); padding: 8px 20px }
.choice.no { background: #f3d4cf; color: var(--red); box-shadow: none }
.choice.yes { background: var(--green); color: #fff; box-shadow: 0 4px 0 var(--deep) }
.bigstars { margin: 20px 0 }
</style>
