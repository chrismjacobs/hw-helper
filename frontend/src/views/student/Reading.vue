<script setup>
// 課文 for one set: 讀 read along · 排 put sentences / paragraphs in order · 填 write the missing 生字.
// 讀 has no score; 排 and 填 earn stars that sync like other attempts (target 'para' / 'story').
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import StoryText from '../../components/StoryText.vue'
import WordBoard from '../../components/WordBoard.vue'
import StarBar from '../../components/StarBar.vue'
import Zhuyin from '../../components/Zhuyin.vue'
import { offline, bestOf, recordAttempt } from '../../lib/offline.js'
import { starsFor } from '../../lib/util.js'
import {
  canSpeak, clauses, keyOf, marksFor, numeral, orderStars, paraTarget, shuffled, speak, stopSpeaking, storyTarget,
} from '../../lib/reading.js'
import * as snd from '../../lib/sound.js'

const props = defineProps({ setId: { type: String, required: true } })
const router = useRouter()

const set = computed(() => offline.bundle?.sets.find((s) => String(s.id) === props.setId))
const reading = computed(() => set.value?.reading)
const items = computed(() => set.value?.items || [])
const mains = computed(() => new Set(items.value.map((it) => it.char)))
const paras = computed(() => (reading.value?.paragraphs || []).map((p, n) => ({ n, ...p, marks: marksFor(p.text, items.value) })))
const settings = computed(() => {
  const s = offline.bundle?.settings
  if (!s || !s.test_only) return s
  return { ...s, write_mode: { ...s.write_mode, faint_outline: false } }
})

const memKey = `reading:${props.setId}`
const saved = JSON.parse(localStorage.getItem(memKey) || '{}')
const tab = ref(['read', 'order', 'gap'].includes(saved.tab) ? saved.tab : 'read')
const showZy = ref(localStorage.getItem('reading:zhuyin') !== 'off')
const size = ref(Number(localStorage.getItem('reading:size')) || 34)
watch(tab, (t) => { localStorage.setItem(memKey, JSON.stringify({ tab: t })); stopReading() })
watch(showZy, (v) => localStorage.setItem('reading:zhuyin', v ? 'on' : 'off'))
watch(size, (v) => localStorage.setItem('reading:size', String(v)))

const msg = ref('')
const bad = ref(false)
function say(t, isBad = false) { msg.value = t; bad.value = isBad }
const stars3 = (n) => ({ got: '★'.repeat(n), left: '★'.repeat(3 - n) })

// --- 讀 read along ------------------------------------------------------------------------------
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
    speak(paras.value[k].text, { onend: () => (all ? go(k + 1) : r === readRun && (speaking.value = null)) })
  }
  go(n)
}
function tapReadChar({ c }) {
  picked.value = mains.value.has(c) ? items.value.find((it) => it.char === c) : null
}

// --- 排 put in order ------------------------------------------------------------------------------
const orderable = computed(() => paras.value.filter((p) => clauses(p.text).length >= 2))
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
  pieces.value = o.kind === 'story'
    ? paras.value.map((p) => ({ k: p.n, text: p.text, zhuyin: p.zhuyin }))
    : clauses(paras.value[o.n].text, paras.value[o.n].zhuyin)
  pool.value = shuffled(pieces.value)
  placed.value = []
  orderMistakes.value = 0
  orderDone.value = false
  orderEarned.value = 0
  started = performance.now()
  say(o.kind === 'story'
    ? 'Put the paragraphs in story order. Tap the first one. 照課文的順序，點第一段。'
    : 'Tap the sentences in the order of the story. 照課文的順序點句子。')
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
    say('Not that one yet. Think about what happens first. 再想想，先發生什麼事？', true)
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

// --- 填 fill the gaps -----------------------------------------------------------------------------
const gappable = computed(() => paras.value.filter((p) => gapsIn(p).length))
function gapsIn(p) { return [...p.text].map((c, i) => (mains.value.has(c) ? i : -1)).filter((i) => i >= 0) }
const gapN = ref(null)
const gapIdx = ref(0)
const gapMistakes = ref(0)
const gapDone = ref(false)
const gapEarned = ref(0)
const board = ref(null)
// Leave room for the header, chips, message and buttons around the square on an iPad screen.
const boardMax = Math.max(260, Math.min(560, window.innerHeight - 380))
const done = ref(0)
const total = ref(1)

const gapPara = computed(() => (gapN.value === null ? null : paras.value[gapN.value]))
const gapPositions = computed(() => (gapPara.value ? gapsIn(gapPara.value) : []))
const gapChar = computed(() => gapPara.value?.text[gapPositions.value[Math.min(gapIdx.value, gapPositions.value.length - 1)]])
const gapBlanks = computed(() => {
  const out = {}
  gapPositions.value.forEach((i, k) => {
    out[`${gapN.value}:${i}`] = gapDone.value || k < gapIdx.value ? 'done' : k === gapIdx.value ? 'now' : 'todo'
  })
  return out
})
// Without 生字 highlighting: the colour would give the gaps away.
const gapParaPlain = computed(() => (gapPara.value ? [{ ...gapPara.value, marks: [] }] : []))

const loader = (c) => {
  const d = offline.bundle?.strokes?.[c]
  if (d) return Promise.resolve(d)
  return fetch(`/api/strokes/${encodeURIComponent(c)}`).then((r) => {
    if (!r.ok) throw new Error('no stroke data')
    return r.json()
  })
}

async function startGap(n) {
  board.value?.cancel()
  gapN.value = n
  gapIdx.value = 0
  gapMistakes.value = 0
  gapDone.value = false
  gapEarned.value = 0
  started = performance.now()
  await quizCurrent()
}

async function quizCurrent() {
  await nextTick()
  const b = board.value
  if (!b) return
  done.value = 0
  total.value = Math.max(1, offline.bundle.strokes[gapChar.value]?.strokes.length || 1)
  say(`Write the missing character (${gapIdx.value + 1} of ${gapPositions.value.length}). 看注音，寫出缺少的字。`)
  b.quiz({
    memory: true,
    onCorrect: () => { snd.ding(); done.value += 1 },
    onMistake: (d) => {
      snd.oops()
      say(settings.value.hint_after_misses && d.mistakesOnStroke >= settings.value.hint_after_misses
        ? 'Look, a hint is flashing. Follow the orange stroke. 照著橘色的筆畫寫。'
        : 'Not that stroke yet, try again. 再試一次！', true)
    },
    onComplete: async (mistakes) => {
      gapMistakes.value += mistakes
      if (gapIdx.value < gapPositions.value.length - 1) {
        snd.next()
        gapIdx.value += 1
        await quizCurrent()
      } else {
        await finishGap()
      }
    },
  })
}

async function finishGap() {
  gapDone.value = true
  const n = gapPositions.value.length
  gapEarned.value = starsFor('write', gapMistakes.value, n, settings.value)
  snd.fanfare()
  board.value?.burst(gapEarned.value)
  say(gapEarned.value === 3 ? 'Perfect from memory! 太棒了！ Perfect!'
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

// --- switching tabs -------------------------------------------------------------------------------
async function enterTab(t) {
  board.value?.cancel()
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
  enterTab(tab.value)
})
onBeforeUnmount(() => { stopReading(); board.value?.cancel() })
</script>

<template>
  <div v-if="set && reading" class="reading">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <div>
          <h1 class="zh">{{ reading.title || set.title }}</h1>
          <div v-if="reading.author" class="muted zh">{{ reading.author }}</div>
        </div>
      </div>
      <div class="hr">
        <div class="tabs zh" role="group" aria-label="課文">
          <button class="tab" :aria-pressed="tab === 'read'" @click="tab = 'read'">讀 Read</button>
          <button class="tab" :aria-pressed="tab === 'order'" @click="tab = 'order'">排 Order</button>
          <button class="tab" :aria-pressed="tab === 'gap'" @click="tab = 'gap'">填 Fill</button>
        </div>
        <button class="pill zh" :aria-pressed="showZy" :class="{ on: showZy }" title="注音 on/off" @click="showZy = !showZy">ㄅㄆㄇ {{ showZy ? '開' : '關' }}</button>
      </div>
    </header>

    <!-- 讀 -->
    <main v-if="tab === 'read'" class="read">
      <div class="row tools">
        <template v-if="canSpeak">
          <button v-if="speaking === null" class="pill primary" @click="readFrom(0, true)">🔊 Read to me 讀給我聽</button>
          <button v-else class="pill" @click="stopReading">⏹ Stop 停</button>
          <span class="muted small">Tap a paragraph number to hear just that part. 點段落號碼聽一段。</span>
        </template>
        <span class="grow"></span>
        <button class="pill small" aria-label="Smaller text" @click="size = Math.max(22, size - 4)">A−</button>
        <button class="pill small" aria-label="Bigger text" @click="size = Math.min(56, size + 4)">A+</button>
      </div>
      <div class="page card">
        <StoryText :paras="paras" :show-zhuyin="showZy" :size="size" :active="speaking" numbered
                   @tap-label="(n) => canSpeak && readFrom(n, false)" @tap-char="tapReadChar" />
      </div>
      <div v-if="picked" class="picked card zh">
        <span class="big">{{ picked.char }}</span><Zhuyin :syl="picked.zhuyin" :size="20" />
        <span class="mean">{{ picked.meaning }}</span>
        <span class="muted">{{ picked.words.map((w) => w.word).join('　') }}</span>
        <span class="grow"></span>
        <router-link class="pill primary" :to="`/practice/${set.id}?item=${picked.id}`">✍ Practise 練習</router-link>
        <button class="pill" aria-label="Close" @click="picked = null">✕</button>
      </div>
    </main>

    <!-- 排 -->
    <main v-else-if="tab === 'order'" class="order">
      <nav class="chips zh" aria-label="選擇">
        <button v-if="paras.length > 1" class="chip" :aria-current="order?.kind === 'story'" @click="startOrder({ kind: 'story' })">
          全文 段落排序 <span class="stars-text"><i>{{ stars3(bestOf(keyOf(storyTarget(set.id)), 'order')).got }}</i>{{ stars3(bestOf(keyOf(storyTarget(set.id)), 'order')).left }}</span>
        </button>
        <button v-for="p in orderable" :key="p.n" class="chip" :aria-current="order?.kind === 'para' && order.n === p.n" @click="startOrder({ kind: 'para', n: p.n })">
          第{{ numeral(p.n) }}段 <span class="stars-text"><i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'order')).got }}</i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'order')).left }}</span>
        </button>
      </nav>

      <template v-if="order">
        <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
        <section class="built card" aria-label="排好的">
          <template v-if="order.kind === 'para'">
            <span class="badge zh">第{{ numeral(order.n) }}段</span>
            <StoryText v-if="placed.length" :vertical="false" :show-zhuyin="showZy" :size="28"
                       :paras="[{ n: 0, text: placed.map((p) => p.text).join(''), zhuyin: placed.flatMap((p) => p.zhuyin) }]" />
            <p v-else class="muted zh">點下面的句子 · Tap the sentences below</p>
          </template>
          <template v-else>
            <div v-for="(p, i) in placed" :key="p.k" class="placed-para">
              <span class="badge zh">{{ numeral(i) }}</span>
              <StoryText :vertical="false" :show-zhuyin="showZy" :size="22" :paras="[{ n: 0, text: p.text, zhuyin: p.zhuyin }]" />
            </div>
            <p v-if="!placed.length" class="muted zh">點下面的段落 · Tap the paragraphs below</p>
          </template>
        </section>

        <div class="pool" :class="{ paras: order.kind === 'story' }">
          <button v-for="p in pool" :key="p.k" class="piece card" :class="{ shake: wrongK === p.k }" @click="tapPiece(p)">
            <StoryText :vertical="false" :show-zhuyin="showZy" :size="order.kind === 'story' ? 22 : 28" :paras="[{ n: 0, text: p.text, zhuyin: p.zhuyin }]" />
          </button>
        </div>

        <div v-if="orderDone" class="row end">
          <StarBar :stars="orderEarned" />
          <button class="pill" @click="startOrder(order)">↺ Again 再一次</button>
          <button class="pill primary" @click="nextOrder">Next →</button>
        </div>
      </template>
    </main>

    <!-- 填 -->
    <main v-else class="gap">
      <p v-if="!gappable.length" class="card">No 生字 appear in this text. 課文裡沒有這課的生字。</p>
      <template v-else>
        <nav class="chips zh" aria-label="選擇段落">
          <button v-for="p in gappable" :key="p.n" class="chip" :aria-current="gapN === p.n" @click="startGap(p.n)">
            第{{ numeral(p.n) }}段 · {{ gapsIn(p).length }}字 <span class="stars-text"><i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'gap')).got }}</i>{{ stars3(bestOf(keyOf(paraTarget(set.id, p.n)), 'gap')).left }}</span>
          </button>
        </nav>
        <div v-if="gapPara" class="gapgrid" :class="{ lefty: settings?.handedness === 'left' }">
          <div class="page card small-page">
            <StoryText :paras="gapParaPlain" :show-zhuyin="showZy" :size="30" :blanks="gapBlanks" numbered />
          </div>
          <section class="coach">
            <div class="stage zh">寫一寫 · {{ Math.min(gapIdx + 1, gapPositions.length) }} / {{ gapPositions.length }}</div>
            <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
            <WordBoard ref="board" :key="`${gapN}:${gapIdx}`" :chars="[gapChar]" :settings="settings" :loader="loader" :max-size="boardMax" />
            <div class="bar" aria-hidden="true"><i :style="{ width: (done / total * 100) + '%' }"></i></div>
            <div class="row">
              <StarBar :stars="gapDone ? gapEarned : bestOf(keyOf(paraTarget(set.id, gapN)), 'gap')" />
              <span class="grow"></span>
              <button class="pill" @click="startGap(gapN)">↺ Again</button>
              <button class="pill primary" @click="nextGap">Next →</button>
            </div>
          </section>
        </div>
      </template>
    </main>
  </div>
</template>

<style scoped>
.reading { -webkit-user-select: none; user-select: none }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(24px, 3.6vw, 36px); line-height: 1.05; color: var(--green) }
.hr { display: flex; gap: 10px; align-items: center; flex-wrap: wrap }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line) }
.tab { padding: 8px 16px; min-height: 44px; border-radius: 999px; font-size: 18px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
.pill.on { outline: 2px solid var(--green) }
main { padding: 8px max(4vw, 16px) 24px; max-width: 1240px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px }
.tools { align-items: center }
.grow { flex: 1 }
.small { font-size: 13px }
.page { height: calc(100vh - 230px); min-height: 360px; padding: 18px; overflow: hidden }
.picked { position: sticky; bottom: 12px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; border-left: 6px solid var(--word) }
.picked .big { font-size: 44px; line-height: 1 }
.picked .mean { font-size: 20px; font-weight: 600 }
.chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px }
.chip { flex: none; min-height: 44px; padding: 8px 14px; border-radius: 999px; background: var(--card); box-shadow: 0 3px 0 var(--line); font-size: 17px; display: inline-flex; gap: 8px; align-items: center }
.chip[aria-current=true] { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
.chip[aria-current=true] .stars-text { color: rgba(255, 255, 255, .5) }
.msg { min-height: 52px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.built { min-height: 90px; display: flex; flex-direction: column; gap: 10px; border: 3px dashed var(--line); box-shadow: none }
.placed-para { display: flex; gap: 10px; align-items: flex-start }
.pool { display: flex; flex-wrap: wrap; gap: 12px }
.pool.paras { flex-direction: column }
.piece { text-align: left; min-height: 60px; padding: 12px 14px; cursor: pointer }
.piece:active { transform: translateY(2px); box-shadow: 0 1px 0 var(--line) }
.shake { animation: shake .45s; box-shadow: 0 3px 0 var(--red), inset 0 0 0 2px var(--red) }
@keyframes shake { 0%, 100% { transform: translateX(0) } 20%, 60% { transform: translateX(-8px) } 40%, 80% { transform: translateX(8px) } }
.end { justify-content: flex-end }
.gapgrid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: clamp(16px, 3vw, 32px); align-items: start }
.gapgrid.lefty .coach { order: -1 }
.small-page { height: calc(100vh - 260px); min-height: 340px }
.coach { display: flex; flex-direction: column; gap: 14px }
.stage { align-self: flex-start; font-size: 15px; color: var(--soft); background: var(--card); padding: 4px 12px; border-radius: 999px }
.bar { height: 12px; background: var(--line); border-radius: 99px; overflow: hidden }
.bar i { display: block; height: 100%; background: var(--green); border-radius: 99px; transition: width .25s }
@media (max-width: 820px) {
  .gapgrid { grid-template-columns: minmax(0, 1fr) }
  .gapgrid.lefty .coach { order: 0 }
  .small-page { height: 46vh }
}
</style>
