<script setup>
// The story of an English set: Read along (tap any word to hear it) · Order the sentences or
// paragraphs · Fill in the spelling words (heard, then written letter by letter). Order and Fill
// earn stars that sync like other attempts (targets 'para' / 'story', as for 課文).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import SpellBoxes from '../../components/SpellBoxes.vue'
import StarBar from '../../components/StarBar.vue'
import { offline, bestOf, recordAttempt } from '../../lib/offline.js'
import { keyOf, orderStars, paraTarget, shuffled, storyTarget } from '../../lib/reading.js'
import { canSpeak, markTokens, sentences, speakEn, spellStars, stopSpeaking, tokens } from '../../lib/english.js'
import * as snd from '../../lib/sound.js'

const props = defineProps({ setId: { type: String, required: true } })
const router = useRouter()

const set = computed(() => offline.bundle?.sets.find((s) => String(s.id) === props.setId))
const reading = computed(() => set.value?.reading)
const items = computed(() => set.value?.items || [])
const settings = computed(() => offline.bundle?.settings)
const voice = computed(() => settings.value?.spelling?.voice || 'en-GB')
const paras = computed(() => (reading.value?.paragraphs || []).map((p, n) => {
  const toks = tokens(p.text)
  return { n, text: p.text, toks, marks: markTokens(toks, items.value) }
}))

const memKey = `story:${props.setId}`
const saved = JSON.parse(localStorage.getItem(memKey) || '{}')
const tab = ref(['read', 'order', 'gap'].includes(saved.tab) ? saved.tab : 'read')
const size = ref(Number(localStorage.getItem('story:size')) || 26)
watch(tab, (t) => { localStorage.setItem(memKey, JSON.stringify({ tab: t })); stopReading() })
watch(size, (v) => localStorage.setItem('story:size', String(v)))

const msg = ref('')
const bad = ref(false)
function say(t, isBad = false) { msg.value = t; bad.value = isBad }
const stars3 = (n) => ({ got: '★'.repeat(n), left: '★'.repeat(3 - n) })

// --- Read -----------------------------------------------------------------------------------------
const speaking = ref(null)
const picked = ref(null)
let readRun = 0

function stopReading() {
  readRun++
  speaking.value = null
  stopSpeaking()
}
function readFrom(n, all) {
  stopReading()
  const r = readRun
  const go = (k) => {
    if (r !== readRun || k >= paras.value.length) { if (r === readRun) speaking.value = null; return }
    speaking.value = k
    speakEn(paras.value[k].text, { lang: voice.value, rate: 0.8, onend: () => (all ? go(k + 1) : r === readRun && (speaking.value = null)) })
  }
  go(n)
}
function tapWord(p, i) {
  stopReading()
  speakEn(p.toks[i].t, { lang: voice.value, rate: 0.7 })
  picked.value = p.marks[i]
}

// --- Order ----------------------------------------------------------------------------------------
const orderable = computed(() => paras.value.filter((p) => sentences(p.text).length >= 2))
const order = ref(null) // { kind: 'para', n } | { kind: 'story' }
const pieces = ref([])
const pool = ref([])
const placed = ref([])
const orderMistakes = ref(0)
const wrongK = ref(null)
const orderDone = ref(false)
const orderEarned = ref(0)
let started = 0

const orderTarget = computed(() => (order.value?.kind === 'story' ? storyTarget(set.value.id) : order.value ? paraTarget(set.value.id, order.value.n) : null))

function startOrder(o) {
  order.value = o
  pieces.value = o.kind === 'story' ? paras.value.map((p) => ({ k: p.n, text: p.text })) : sentences(paras.value[o.n].text)
  pool.value = shuffled(pieces.value)
  placed.value = []
  orderMistakes.value = 0
  orderDone.value = false
  orderEarned.value = 0
  started = performance.now()
  say(o.kind === 'story' ? 'Put the paragraphs in story order. Tap the first one. 照故事的順序，點第一段。'
    : 'Tap the sentences in story order. 照故事的順序點句子。')
}

function tapPiece(p) {
  if (orderDone.value) return
  if (p.k === pieces.value[placed.value.length].k) {
    snd.ding()
    placed.value.push(p)
    pool.value = pool.value.filter((x) => x !== p)
    say(pool.value.length ? 'Yes! What comes next? 對了！下一個呢？' : '')
    if (!pool.value.length) finishOrder()
  } else {
    snd.oops()
    orderMistakes.value += 1
    wrongK.value = p.k
    setTimeout(() => { if (wrongK.value === p.k) wrongK.value = null }, 600)
    say('Not that one yet. What happens first? 再想想，先發生什麼事？', true)
  }
}

async function finishOrder() {
  orderDone.value = true
  orderEarned.value = orderStars(orderMistakes.value, pieces.value.length)
  snd.fanfare()
  say(orderEarned.value === 3 ? 'Perfect order! 太棒了！全部都對！'
    : orderEarned.value === 2 ? 'Great job! 很不錯！ Try again for 3 stars.' : 'You finished it! 再加油！ Read the story and try again.')
  await recordAttempt({ targetType: orderTarget.value.type, targetId: orderTarget.value.id, mode: 'order', mistakes: orderMistakes.value, stars: orderEarned.value, durationMs: performance.now() - started })
}

function nextOrder() {
  const list = orderable.value
  if (order.value?.kind === 'story') return startOrder(list.length ? { kind: 'para', n: list[0].n } : { kind: 'story' })
  const at = list.findIndex((p) => p.n === order.value?.n)
  if (at >= 0 && at < list.length - 1) startOrder({ kind: 'para', n: list[at + 1].n })
  else startOrder({ kind: 'story' })
}

// --- Fill: spell the missing words ------------------------------------------------------------------
// Blank the first time each spelling word appears in the paragraph (later repeats stay visible).
function gapsIn(p) {
  const seen = new Set()
  return p.marks.map((m, i) => {
    if (!m || seen.has(m.id)) return -1
    seen.add(m.id)
    return i
  }).filter((i) => i >= 0)
}
const gappable = computed(() => paras.value.filter((p) => gapsIn(p).length))
const gapN = ref(null)
const gapIdx = ref(0)
const gapMistakes = ref(0)
const gapLetters = ref(0)
const gapDone = ref(false)
const gapEarned = ref(0)
const boxes = ref(null)
const blankDone = ref(false) // feedback 'end': the current word has been checked

const gapPara = computed(() => (gapN.value === null ? null : paras.value[gapN.value]))
const gapPositions = computed(() => (gapPara.value ? gapsIn(gapPara.value) : []))
const gapTok = computed(() => gapPara.value?.toks[gapPositions.value[Math.min(gapIdx.value, gapPositions.value.length - 1)]]?.t || '')
const atEnd = computed(() => settings.value?.spelling?.feedback === 'end')
const fillSize = computed(() => Math.max(52, Math.min(96, Math.floor((Math.min(window.innerWidth, 1100) - 80) / Math.max(4, gapTok.value.length)) - 12)))

function blankState(i) {
  const k = gapPositions.value.indexOf(i)
  if (k < 0) return ''
  return gapDone.value || k < gapIdx.value ? 'done' : k === gapIdx.value ? 'now' : 'todo'
}

function sayGap() { speakEn(gapTok.value, { lang: voice.value, rate: 0.7 }) }

async function startGap(n) {
  gapN.value = n
  gapIdx.value = 0
  gapMistakes.value = 0
  gapLetters.value = 0
  gapDone.value = false
  gapEarned.value = 0
  started = performance.now()
  await blankStart()
}

async function blankStart() {
  blankDone.value = false
  await nextTick()
  boxes.value?.reset()
  say(`Listen and spell the missing word (${gapIdx.value + 1} of ${gapPositions.value.length}). 聽一聽，拼出缺少的字。`)
  sayGap()
}

function onSlip({ hint }) {
  say(hint ? 'Look, the letter is showing faintly. 看淡淡的字母。' : 'Not that letter. Try again! 再試一次！', true)
}

async function onBlankComplete({ mistakes, letters }) {
  gapMistakes.value += mistakes
  gapLetters.value += letters
  if (atEnd.value) {
    blankDone.value = true // let the child see the marked boxes before moving on
    say(mistakes ? `The word is "${gapTok.value}". 看看正確的拼法。` : 'Yes! 對了！', !!mistakes)
    return
  }
  await nextBlank()
}

async function nextBlank() {
  if (gapIdx.value < gapPositions.value.length - 1) {
    snd.next()
    gapIdx.value += 1
    await blankStart()
  } else {
    await finishGap()
  }
}

async function finishGap() {
  gapDone.value = true
  gapEarned.value = spellStars(gapMistakes.value, gapLetters.value)
  snd.fanfare()
  say(gapEarned.value === 3 ? 'Perfect spelling! 太棒了！ Perfect!'
    : gapEarned.value === 2 ? `Great job! 很不錯！ Only ${gapMistakes.value} slip${gapMistakes.value > 1 ? 's' : ''}.`
      : 'You finished it! 再加油！ Try again for more stars.')
  const t = paraTarget(set.value.id, gapN.value)
  await recordAttempt({ targetType: t.type, targetId: t.id, mode: 'gap', mistakes: gapMistakes.value, stars: gapEarned.value, durationMs: performance.now() - started })
}

function nextGap() {
  const list = gappable.value
  const at = list.findIndex((p) => p.n === gapN.value)
  startGap(list[(at + 1) % list.length].n)
}

// --- switching tabs ---------------------------------------------------------------------------------
async function enterTab(t) {
  picked.value = null
  msg.value = ''
  if (t === 'order' && !order.value) startOrder(orderable.value.length ? { kind: 'para', n: orderable.value[0].n } : { kind: 'story' })
  if (t === 'gap' && gappable.value.length) {
    await nextTick()
    startGap(gapN.value ?? gappable.value[0].n)
  }
}
watch(tab, enterTab)

onMounted(() => {
  if (!set.value || !reading.value) { router.replace('/'); return }
  if (set.value.lang !== 'en') { router.replace(`/reading/${props.setId}`); return }
  enterTab(tab.value)
})
onBeforeUnmount(stopReading)
</script>

<template>
  <div v-if="set && reading" class="story" lang="en">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <div>
          <h1>{{ reading.title || set.title }}</h1>
          <div v-if="reading.author" class="muted">{{ reading.author }}</div>
        </div>
      </div>
      <div class="tabs zh" role="group" aria-label="Story">
        <button class="tab" :aria-pressed="tab === 'read'" @click="tab = 'read'">讀 Read</button>
        <button class="tab" :aria-pressed="tab === 'order'" @click="tab = 'order'">排 Order</button>
        <button class="tab" :aria-pressed="tab === 'gap'" @click="tab = 'gap'">填 Fill</button>
      </div>
    </header>

    <!-- Read -->
    <main v-if="tab === 'read'">
      <div class="row tools">
        <template v-if="canSpeak">
          <button v-if="speaking === null" class="pill primary" @click="readFrom(0, true)">🔊 Read to me 讀給我聽</button>
          <button v-else class="pill" @click="stopReading">⏹ Stop 停</button>
          <span class="muted small">Tap a number to hear that paragraph, or any word to hear it. 點字聽發音。</span>
        </template>
        <span class="grow"></span>
        <button class="pill small" aria-label="Smaller text" @click="size = Math.max(18, size - 3)">A−</button>
        <button class="pill small" aria-label="Bigger text" @click="size = Math.min(44, size + 3)">A+</button>
      </div>
      <article class="page card" :style="{ fontSize: size + 'px' }">
        <p v-for="p in paras" :key="p.n" class="para" :class="{ active: speaking === p.n }">
          <button class="num" :aria-label="`Paragraph ${p.n + 1}`" @click="canSpeak && readFrom(p.n, false)">{{ p.n + 1 }}</button>
          <span v-for="(tk, i) in p.toks" :key="i" :class="{ w: tk.word, sp: p.marks[i] }" @click="tk.word && tapWord(p, i)">{{ tk.t }}</span>
        </p>
      </article>
      <div v-if="picked" class="picked card">
        <span class="big">{{ picked.char }}</span>
        <span class="mean zh">{{ picked.meaning }}</span>
        <span class="grow"></span>
        <router-link class="pill primary" :to="`/spell/${set.id}?item=${picked.id}`">✍ Practise 練習</router-link>
        <button class="pill" aria-label="Close" @click="picked = null">✕</button>
      </div>
    </main>

    <!-- Order -->
    <main v-else-if="tab === 'order'">
      <nav class="chips zh" aria-label="Choose">
        <button v-if="paras.length > 1" class="chip" :aria-current="order?.kind === 'story'" @click="startOrder({ kind: 'story' })">
          Whole story 段落排序 <span class="stars-text"><i>{{ stars3(bestOf(keyOf(storyTarget(set.id)), 'order')).got }}</i>{{ stars3(bestOf(keyOf(storyTarget(set.id)), 'order')).left }}</span>
        </button>
        <button v-for="p in orderable" :key="p.n" class="chip" :aria-current="order?.kind === 'para' && order.n === p.n" @click="startOrder({ kind: 'para', n: p.n })">
          Paragraph {{ p.n + 1 }} <span class="stars-text"><i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'order')).got }}</i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'order')).left }}</span>
        </button>
      </nav>

      <template v-if="order">
        <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
        <section class="built card" aria-label="In order">
          <template v-if="order.kind === 'para'">
            <p v-if="placed.length" class="placed-text">{{ placed.map((p) => p.text).join(' ') }}</p>
            <p v-else class="muted">Tap the sentences below · 點下面的句子</p>
          </template>
          <template v-else>
            <div v-for="(p, i) in placed" :key="p.k" class="placed-para"><span class="badge">{{ i + 1 }}</span><p>{{ p.text }}</p></div>
            <p v-if="!placed.length" class="muted">Tap the paragraphs below · 點下面的段落</p>
          </template>
        </section>
        <div class="pool" :class="{ paras: order.kind === 'story' }">
          <button v-for="p in pool" :key="p.k" class="piece card" :class="{ shake: wrongK === p.k, long: order.kind === 'story' }" @click="tapPiece(p)">{{ p.text }}</button>
        </div>
        <div v-if="orderDone" class="row end">
          <StarBar :stars="orderEarned" />
          <button class="pill" @click="startOrder(order)">↺ Again 再一次</button>
          <button class="pill primary" @click="nextOrder">Next →</button>
        </div>
      </template>
    </main>

    <!-- Fill -->
    <main v-else>
      <p v-if="!gappable.length" class="card">None of the spelling words appear in this story.</p>
      <template v-else>
        <nav class="chips zh" aria-label="Choose a paragraph">
          <button v-for="p in gappable" :key="p.n" class="chip" :aria-current="gapN === p.n" @click="startGap(p.n)">
            Paragraph {{ p.n + 1 }} · {{ gapsIn(p).length }} <span class="stars-text"><i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'gap')).got }}</i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'gap')).left }}</span>
          </button>
        </nav>
        <template v-if="gapPara">
          <p class="page card gap-text">
            <span v-for="(tk, i) in gapPara.toks" :key="i" :class="blankState(i) && ['blank', blankState(i)]">{{ blankState(i) && blankState(i) !== 'done' ? ' '.repeat(Math.max(4, tk.t.length)) : tk.t }}</span>
          </p>
          <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
          <template v-if="!gapDone">
            <div class="row">
              <button v-if="canSpeak" class="pill primary" @click="sayGap">🔊 Hear the word 聽</button>
              <span class="muted">{{ Math.min(gapIdx + 1, gapPositions.length) }} / {{ gapPositions.length }}</span>
            </div>
            <SpellBoxes ref="boxes" :key="`${gapN}:${gapIdx}`" :word="gapTok" mode="spell" :settings="settings" :size="fillSize"
                        @slip="onSlip" @complete="onBlankComplete" />
          </template>
          <div class="row end">
            <StarBar :stars="gapDone ? gapEarned : bestOf(keyOf(paraTarget(set.id, gapN)), 'gap')" />
            <span class="grow"></span>
            <button v-if="atEnd && !gapDone && !blankDone" class="pill primary" @click="boxes?.check()">Done ✓ 寫好了</button>
            <button v-if="atEnd && blankDone && !gapDone" class="pill primary" @click="nextBlank">Next word →</button>
            <button class="pill" @click="startGap(gapN)">↺ Again</button>
            <button class="pill primary" @click="nextGap">Next →</button>
          </div>
        </template>
      </template>
    </main>
  </div>
</template>

<style scoped>
.story { -webkit-user-select: none; user-select: none }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(24px, 3.6vw, 36px); line-height: 1.05; color: var(--green) }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line) }
.tab { padding: 8px 16px; min-height: 44px; border-radius: 999px; font-size: 18px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
main { padding: 8px max(4vw, 16px) 24px; max-width: 1100px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px }
.tools { align-items: center }
.grow { flex: 1 }
.small { font-size: 13px }
.page { line-height: 1.7; padding: 20px 24px }
.para { margin: 0 0 .8em; padding: .2em .4em; border-radius: 12px; transition: background .2s }
.para.active { background: rgba(255, 154, 31, .18) }
.num { display: inline-flex; align-items: center; justify-content: center; width: 1.4em; height: 1.4em; font-size: .7em; margin-right: .5em; border: 2px solid var(--word); color: var(--word); border-radius: 6px; background: var(--card); vertical-align: middle }
.w { cursor: pointer; border-radius: 4px }
.w:active { background: rgba(255, 154, 31, .3) }
.w.sp { color: var(--word); font-weight: 700 }
.picked { position: sticky; bottom: 12px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap; border-left: 6px solid var(--word) }
.picked .big { font: 600 36px/1 "Fredoka", system-ui, sans-serif }
.picked .mean { font-size: 22px }
.chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px }
.chip { flex: none; min-height: 44px; padding: 8px 14px; border-radius: 999px; background: var(--card); box-shadow: 0 3px 0 var(--line); font-size: 17px; display: inline-flex; gap: 8px; align-items: center }
.chip[aria-current=true] { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
.chip[aria-current=true] .stars-text { color: rgba(255, 255, 255, .5) }
.msg { min-height: 52px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.built { min-height: 90px; display: flex; flex-direction: column; gap: 10px; border: 3px dashed var(--line); box-shadow: none; font-size: 22px; line-height: 1.5 }
.built p { margin: 0 }
.placed-para { display: flex; gap: 10px; align-items: flex-start; font-size: 18px }
.pool { display: flex; flex-wrap: wrap; gap: 12px }
.pool.paras { flex-direction: column }
.piece { text-align: left; min-height: 60px; padding: 12px 16px; font-size: 22px; line-height: 1.4; cursor: pointer }
.piece.long { font-size: 18px }
.piece:active { transform: translateY(2px); box-shadow: 0 1px 0 var(--line) }
.shake { animation: shake .45s; box-shadow: 0 3px 0 var(--red), inset 0 0 0 2px var(--red) }
@keyframes shake { 0%, 100% { transform: translateX(0) } 20%, 60% { transform: translateX(-8px) } 40%, 80% { transform: translateX(8px) } }
.end { justify-content: flex-end; align-items: center }
.gap-text { font-size: 24px; margin: 0 }
.blank { display: inline-block; min-width: 3em; border-bottom: 3px solid var(--soft); border-radius: 4px; padding: 0 .2em; white-space: pre }
.blank.now { border-bottom-color: var(--stroke); background: rgba(255, 154, 31, .18) }
.blank.done { color: var(--green); font-weight: 700; border-bottom-color: var(--green) }
</style>
