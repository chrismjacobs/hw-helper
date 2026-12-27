<script setup>
// 測驗 Test: run through a set's 生字 (單字) or 詞語 from memory, in random order by default; for an
// English set, its spelling words (spoken, one box per letter as in 拼 Spell, 3 stars = no slips). The
// answer is never shown first: only zhuyin (+ meaning, per settings) and 🔊 for words. Correct = 3
// stars (the parent's star rule); the score counts the first try. With slips: ↺ Again (good
// characters of a word stay, as in Practice) or Next. After every few correct answers (after Again
// too): a Bubble Blaster round.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import WordBoard from '../../components/WordBoard.vue'
import SpellBoxes from '../../components/SpellBoxes.vue'
import StarBar from '../../components/StarBar.vue'
import Zhuyin from '../../components/Zhuyin.vue'
import RewardGame from '../../components/RewardGame.vue'
import { offline, recordAttempt } from '../../lib/offline.js'
import { starsFor } from '../../lib/util.js'
import * as snd from '../../lib/sound.js'
import { canSpeak, speakWith, stopSpeaking } from '../../lib/voices.js'
import { speakEn, spellStars } from '../../lib/english.js'
import { preloadSetWords } from '../../lib/clips.js'
import { SHOP_ITEMS, buyItem, heldItems, refreshShop, shop, useItem } from '../../lib/shop.js'

const props = defineProps({ setId: { type: String, required: true } })
const router = useRouter()

const set = computed(() => offline.bundle?.sets.find((s) => String(s.id) === props.setId))
// Always a real test: no faint outline. Stroke hints still follow hint_after_misses. Chinese stroke
// accuracy gets stricter with each finished test of the set (see `level`); English is unchanged.
const settings = computed(() => {
  const s = offline.bundle?.settings
  if (!s) return s
  const out = { ...s, write_mode: { ...s.write_mode, faint_outline: false } }
  if (!isEn.value && runLevel.value && phase.value !== 'setup') out.strictness = runLevel.value
  return out
})
// English sets: spelling words, one Scribble box per letter (as in 拼 Spell).
const isEn = computed(() => set.value?.lang === 'en')
const voice = computed(() => settings.value?.spelling?.voice || 'en-GB')
const reward = computed(() => ({ every: 3, seconds: 90, ...(settings.value?.reward_game || {}) }))
// Bubble Blaster shop (start screen): prices from the server, else the device's settings copy.
const prices = computed(() => shop.prices || reward.value.prices || { bomb: 50, shield: 60, time: 80 })
const online = ref(navigator.onLine)
const onNet = () => { online.value = navigator.onLine; if (online.value) refreshShop() }
window.addEventListener('online', onNet)
window.addEventListener('offline', onNet)
onBeforeUnmount(() => { window.removeEventListener('online', onNet); window.removeEventListener('offline', onNet) })
async function buy(k) { if (await buyItem(k)) snd.ding() }

function sayWord(text) {
  if (!text) return
  if (isEn.value) speakEn(text, { lang: voice.value, word: true })
  else speakWith('zh', text, { lang: 'zh-TW', slower: true })
}
onBeforeUnmount(stopSpeaking)

// --- setup ------------------------------------------------------------------------------------
const PREF = 'testPrefs'
const prefs = JSON.parse(localStorage.getItem(PREF) || '{}')
const kind = ref(prefs.kind === 'word' ? 'word' : 'char')
const shuffleOn = ref(prefs.shuffle !== false)
const phase = ref('setup') // setup | run | done

// --- levels -------------------------------------------------------------------------------------
// Each set has a track per kind: 單字, 詞語 (Chinese) or the spelling words (English). A track is 3
// tests, always starting easy whatever the parent's strictness setting: Level 1 Gentle, 2 Normal,
// 3 Strict (Chinese stroke accuracy; English spelling is the same at every level). Each of those 3
// tests comes with Bubble Blaster rounds; once the track is done the set can still be tested, at
// Strict, but without the game. A test counts when a full run reaches the results; "test the
// missed ones" belongs to the test it follows (same level and game) and does not count.
// Records live on this device (localStorage testRecords).
const LEVELS = ['gentle', 'normal', 'test']
const LEVEL_NAMES = { gentle: 'Gentle 寬鬆', normal: 'Normal 普通', test: 'Strict 嚴格' }
const REC = 'testRecords' // 'setId:char' → [{ right, total, at }] one per level done
function loadRecords() {
  const recs = JSON.parse(localStorage.getItem(REC) || '{}')
  // Earlier version kept only a count per track: those tests are done, scores unknown.
  const old = JSON.parse(localStorage.getItem('testLevels') || 'null')
  if (old) {
    for (const [k, n] of Object.entries(old)) {
      if (!recs[k]) recs[k] = Array.from({ length: Math.min(n, 3) }, () => ({ right: null, total: null, at: null }))
    }
    localStorage.setItem(REC, JSON.stringify(recs))
    localStorage.removeItem('testLevels')
  }
  return recs
}
const records = ref(loadRecords())
const trackKey = (k) => `${props.setId}:${k}`
const tracks = computed(() => (isEn.value ? [{ k: 'en', name: 'Spelling 拼字' }]
  : [{ k: 'char', name: '單字 Characters' }, { k: 'word', name: '詞語 Words' }]))
const curTrack = computed(() => (isEn.value ? 'en' : kind.value))
const doneOf = (k) => (records.value[trackKey(k)] || []).length
const levelIndex = computed(() => Math.min(doneOf(curTrack.value), LEVELS.length - 1))
const level = computed(() => LEVELS[levelIndex.value])
const trackDone = computed(() => doneOf(curTrack.value) >= LEVELS.length)
const levelNo = (lv) => LEVELS.indexOf(lv) + 1
const runLevel = ref(null) // fixed for a run (and its "missed ones" retest)
const runGame = ref(false) // this run comes with Bubble Blaster rounds
const runTrack = ref('')
let fullRun = false
function recordTest(right, total) {
  const k = trackKey(runTrack.value)
  const list = records.value[k] || []
  if (list.length >= LEVELS.length) return
  records.value = { ...records.value, [k]: [...list, { right, total, at: new Date().toISOString() }] }
  localStorage.setItem(REC, JSON.stringify(records.value))
}
const gameEvery = computed(() => (runGame.value ? reward.value.every : 0))
const recOf = (k) => records.value[trackKey(k)] || []
const stepName = (i) => (isEn.value ? `Test ${i + 1}` : LEVEL_NAMES[LEVELS[i]])

const allTargets = computed(() => {
  const items = set.value?.items || []
  if (isEn.value) return items.map((it) => ({ type: 'item', id: it.id, item: it, chars: [], en: true }))
  if (kind.value === 'char') return items.map((it) => ({ type: 'item', id: it.id, item: it, chars: [it.char] }))
  return items.flatMap((it) => it.words.map((w) => ({ type: 'word', id: w.id, item: it, word: w, chars: [...w.word] })))
})

function shuffled(a) {
  const out = [...a]
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

// --- run ----------------------------------------------------------------------------------------
const queue = ref([])
const pos = ref(0)
const results = ref({}) // key → { first: stars of the first try, best }
const correctCount = ref(0) // questions written correctly this run, at the first try or after Again (for the game)
const game = ref(false) // reward round showing
const gameReady = ref(false) // earned: shown as a button after the fanfare
const attempt = ref(0) // first try = 0
const finished = ref(false)
const earned = ref(0)
const msg = ref('')
const bad = ref(false)
const done = ref(0)
const total = ref(1)
const board = ref(null)
const boxes = ref(null)
let started = 0

const cur = computed(() => queue.value[pos.value])
const key = (t) => `${t.type}:${t.id}`
const curKey = computed(() => (cur.value ? key(cur.value) : ''))
const strokesOf = (c) => offline.bundle?.strokes?.[c]?.strokes.length || 0
const showMeaning = computed(() => finished.value || (isEn.value
  ? settings.value?.spelling?.show_meaning !== false
  : settings.value?.write_mode?.show_meaning !== false))
// Spelling: check every letter, or all on Done (settings.spelling.feedback).
const atEnd = computed(() => settings.value?.spelling?.feedback === 'end')
const boxSize = computed(() => {
  const n = (cur.value?.item.char.length || 4) + (atEnd.value ? settings.value?.spelling?.spare || 0 : 0)
  return Math.max(56, Math.min(110, Math.floor((Math.min(window.innerWidth, 1100) - 80) / n) - 12))
})

function begin(list, retest = false) {
  localStorage.setItem(PREF, JSON.stringify({ kind: kind.value, shuffle: shuffleOn.value }))
  fullRun = !retest
  if (!retest || !runLevel.value) {
    runLevel.value = level.value
    runTrack.value = curTrack.value
    runGame.value = reward.value.every > 0 && !trackDone.value
  }
  queue.value = shuffleOn.value ? shuffled(list) : [...list]
  pos.value = 0
  results.value = {}
  correctCount.value = 0
  phase.value = 'run'
  startTarget()
}

const loader = (c) => {
  const d = offline.bundle?.strokes?.[c]
  if (d) return Promise.resolve(d)
  return fetch(`/api/strokes/${encodeURIComponent(c)}`).then((r) => {
    if (!r.ok) throw new Error('no stroke data')
    return r.json()
  })
}

function say(t, isBad = false) { msg.value = t; bad.value = isBad }

// 寫 of a word with word_strictness 'char': characters within the 3-star slips stay on Again.
let charSlips = null
const keepGood = computed(() => settings.value?.word_strictness !== 'word')
function goodChars() {
  const three = settings.value?.stars?.three ?? 0
  return (charSlips || []).map((v, k) => (v <= three ? k : -1)).filter((k) => k >= 0)
}

async function startTarget(again = false) {
  const t = cur.value
  if (!t) return
  let keep = []
  if (again && keepGood.value && charSlips && t.chars.length > 1) keep = goodChars()
  if (keep.length >= t.chars.length) keep = []
  if (!again) attempt.value = 0
  if (t.en) {
    finished.value = false
    earned.value = 0
    redoCount.value = 0
    started = performance.now()
    say('Listen, then write the word. One letter in each box. 聽一聽，一格寫一個字母。')
    await nextTick()
    boxes.value?.reset()
    sayWord(t.item.char)
    return
  }
  if (!again) charSlips = null
  if (!keep.length) charSlips = null
  finished.value = false
  earned.value = 0
  total.value = Math.max(1, t.chars.reduce((a, c) => a + strokesOf(c), 0))
  done.value = keep.reduce((a, k) => a + strokesOf(t.chars[k]), 0)
  started = performance.now()
  await nextTick()
  const b = board.value
  if (!b) return
  if (t.type === 'word' && !keep.length) sayWord(t.word.word)
  say(keep.length ? 'Your good characters stay. Write the others again. 寫得好的字留著，再寫其他的！'
    : t.type === 'word' ? 'Listen and write the word. 聽音寫詞語！' : 'Write it from memory. 憑記憶寫寫看！')
  b.quiz({
    memory: true,
    keep,
    onCorrect: () => { snd.ding(); done.value += 1 },
    onMistake: (d) => {
      snd.oops()
      say(settings.value.hint_after_misses && d.mistakesOnStroke >= settings.value.hint_after_misses
        ? 'Look, a hint is flashing. Follow the orange stroke. 照著橘色的筆畫寫。'
        : 'Not that stroke, try again. 再試一次！', true)
    },
    onCharDone: () => { snd.next() },
    onComplete: (mistakes, perChar) => finish(mistakes, perChar),
  })
}

const redoCount = ref(0)

async function finish(mistakes, perChar) {
  const t = cur.value
  const n = t.chars.length
  if (charSlips) mistakes = perChar.reduce((a, v, k) => a + (v ?? charSlips[k]), 0)
  charSlips = perChar.map((v, k) => v ?? charSlips?.[k] ?? 0)
  const stars = starsFor('write', mistakes, n, settings.value)
  const redoSome = stars < 3 && keepGood.value && n > 1 && goodChars().length > 0
  redoCount.value = redoSome ? n - goodChars().length : 0
  board.value?.burst(stars)
  await settle(t, stars, mistakes, 'write')
}

// English: the spelling boxes are done (3 stars = no slips, as in 拼 Spell).
async function finishSpell({ mistakes, letters }) {
  const t = cur.value
  redoCount.value = 0
  sayWord(t.item.char)
  await settle(t, spellStars(mistakes, letters), mistakes, 'spell')
}

async function settle(t, stars, mistakes, mode) {
  earned.value = stars
  finished.value = true
  const r = results.value[key(t)] || (results.value[key(t)] = { first: stars, best: 0, target: t })
  r.best = Math.max(r.best, stars)
  const correct = stars === 3
  if (correct) {
    // Counts for the game whether right at the first try or after Again (once per question:
    // Again is only offered while it is not correct yet).
    correctCount.value += 1
    say(attempt.value === 0 ? 'Correct! 答對了！ 太棒了！' : 'You got it this time! 這次寫對了！')
    if (gameEvery.value > 0 && correctCount.value % gameEvery.value === 0) gameReady.value = true
  } else {
    say(`${mistakes} slip${mistakes === 1 ? '' : 's'}. Tap ↺ Again to practise it, or Next. 按「↺ Again」再寫一次。`, true)
  }
  snd.fanfare()
  attempt.value += 1
  await recordAttempt({ targetType: t.type, targetId: t.id, mode, mistakes, stars, durationMs: performance.now() - started,
    settings: settings.value })
}

function again() {
  snd.tick()
  board.value?.cancel()
  startTarget(true)
}

function onSpellSlip({ hint }) {
  say(hint ? 'Look, the letter is showing faintly. 看淡淡的字母。' : 'Not that letter. Try again! 再試一次！', true)
}

function next() {
  stopSpeaking()
  board.value?.cancel()
  // Skipped without finishing: counts as missed.
  if (cur.value && !results.value[curKey.value]) results.value[curKey.value] = { first: 0, best: 0, target: cur.value }
  if (pos.value >= queue.value.length - 1) {
    if (fullRun) {
      const vals = Object.values(results.value) // skipped ones are in as missed (above)
      recordTest(vals.filter((r) => r.first === 3).length, vals.length)
    }
    fullRun = false
    phase.value = 'done'
    snd.fanfare()
    return
  }
  pos.value += 1
  startTarget()
}

const gameItems = ref([]) // shop helpers held when this round opened
function playGame() { gameItems.value = heldItems(); gameReady.value = false; game.value = true }
function gameOver() { game.value = false; next() }

// --- results ------------------------------------------------------------------------------------
const list = computed(() => Object.values(results.value))
const firstRight = computed(() => list.value.filter((r) => r.first === 3).length)
const missed = computed(() => list.value.filter((r) => r.first < 3))
const label = (t) => (t.type === 'item' ? t.item.char : t.word.word)
const hintOf = (t) => (t.en ? t.item.meaning || '' : zhuyinOf(t).join(' '))
const zhuyinOf = (t) => (t.type === 'item' ? [t.item.zhuyin] : t.word.zhuyin)

// In 單字 tests, the words around the character are the clue (character masked, as on a 生字 test).
function maskWord(w, ch) { return [...w.word].map((c) => ({ c, target: c === ch })) }

onMounted(() => {
  if (!set.value) { router.replace('/'); return }
  if (!['zh', 'en'].includes(set.value.lang || 'zh')) { router.replace(`/japanese/${props.setId}`); return }
  preloadSetWords(set.value)
  refreshShop()
})
</script>

<template>
  <div v-if="set" class="test">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <h1 class="zh">📝 測驗 · {{ set.title }}</h1>
      </div>
      <div v-if="phase === 'run'" class="score" aria-live="polite">
        <span v-if="!isEn && runLevel" class="lv zh" :data-lv="runLevel">Lv {{ levelNo(runLevel) }}</span>
        {{ pos + 1 }} / {{ queue.length }} · ✔ {{ correctCount }}
        <span v-if="gameEvery" class="till">🎮 {{ gameEvery - (correctCount % gameEvery) }}</span>
      </div>
    </header>

    <!-- Setup -->
    <section v-if="phase === 'setup'" class="card setup">
      <p class="zh lead">{{ isEn ? 'Listen and spell each word. 聽一聽，拼出每個單字！' : 'No peeking! Write each one from memory. 不看答案，憑記憶寫！' }}</p>
      <div v-if="!isEn" class="tabs zh" role="group" aria-label="測驗內容">
        <button class="tab" :aria-pressed="kind === 'char'" @click="kind = 'char'">單字 Characters</button>
        <button class="tab" :aria-pressed="kind === 'word'" @click="kind = 'word'">詞語 Words</button>
      </div>
      <div class="record" aria-label="Tests done 測驗紀錄">
        <div v-for="t in tracks" :key="t.k" class="track" :class="{ cur: t.k === curTrack }">
          <span class="tname zh">{{ t.name }}</span>
          <div class="steps">
            <span v-for="(lv, i) in LEVELS" :key="lv" class="step zh" :data-lv="isEn ? 'en' : lv"
                  :class="{ done: recOf(t.k)[i], next: i === recOf(t.k).length }">
              <b>{{ recOf(t.k)[i] ? '✔' : i + 1 }}</b>
              <small>{{ stepName(i) }}</small>
              <small v-if="recOf(t.k)[i]?.total" class="sc">{{ recOf(t.k)[i].right }}/{{ recOf(t.k)[i].total }}</small>
            </span>
            <span class="trophy" :class="{ won: recOf(t.k).length >= 3 }" aria-hidden="true">🏆</span>
          </div>
        </div>
      </div>
      <p v-if="trackDone" class="level zh" data-lv="done">
        <b>All 3 tests done! 三關都完成了！🏆</b>
        <span class="muted">You can test yourself again (Strict), but Bubble Blaster is finished for this {{ isEn ? 'set' : 'one' }}. 還可以再考，但沒有遊戲了。</span>
      </p>
      <p v-else class="level zh" :data-lv="isEn ? 'en' : level">
        <b>{{ isEn ? `Test ${levelIndex + 1} of 3 第${levelIndex + 1}關` : `Level ${levelNo(level)} 第${levelNo(level)}關 · ${LEVEL_NAMES[level]}` }}</b>
        <span class="muted">{{ isEn ? 'Three tests with Bubble Blaster for each set. 每課有三次遊戲測驗。'
          : level === 'test' ? 'Strokes must be neat, like a real test. 筆畫要寫工整！'
          : 'Each test gets a little stricter. 每次測驗都會嚴格一點。' }}</span>
      </p>
      <label class="check"><input v-model="shuffleOn" type="checkbox"> 🔀 Random order 隨機順序</label>
      <p class="muted">{{ allTargets.length }} {{ isEn ? 'spelling words 個英文單字' : kind === 'char' ? 'characters 個字' : 'words 個詞語' }}
        <template v-if="reward.every && !trackDone"> · 🎮 Bubble Blaster after every {{ reward.every }} correct!</template></p>
      <section v-if="reward.every && !trackDone" class="shop" aria-label="Bubble Blaster shop">
        <h3 class="zh">🛒 Bubble Blaster shop 商店
          <span class="rings" title="Golden rings 金環"><span class="ring" aria-hidden="true"></span>{{ shop.rings ?? '–' }}</span></h3>
        <div class="shelf">
          <div v-for="it in SHOP_ITEMS" :key="it.key" class="ware" :class="{ have: shop.items[it.key] }">
            <span class="icon" aria-hidden="true">{{ it.icon }}</span>
            <b class="zh">{{ it.name }}</b>
            <span class="muted zh about">{{ it.about }}</span>
            <span v-if="shop.items[it.key]" class="got zh">✔ Ready 已擁有</span>
            <button v-else class="pill" :disabled="!online || shop.busy || shop.rings == null || shop.rings < prices[it.key]"
                    :aria-label="`Buy for ${prices[it.key]} rings`" @click="buy(it.key)"><span class="ring" aria-hidden="true"></span>{{ prices[it.key] }}</button>
          </div>
        </div>
        <p v-if="!online" class="muted zh small">The shop needs Wi-Fi. Items you have still work. 商店需要網路，已有的道具還能用。</p>
        <p v-else-if="shop.error" class="err zh" role="alert">{{ shop.error }}</p>
        <p v-else class="muted zh small">One of each. Tap its button at the top of the game to use it. 每種一個，在遊戲上方按按鈕使用。</p>
      </section>
      <button class="pill primary big" :disabled="!allTargets.length" @click="begin(allTargets)">Start 開始 →</button>
    </section>

    <!-- Run: English spelling -->
    <main v-else-if="phase === 'run' && cur && cur.en" class="en">
      <div class="bar" aria-hidden="true"><i :style="{ width: ((pos + (finished ? 1 : 0)) / queue.length * 100) + '%' }"></i></div>
      <section class="prompt card">
        <button v-if="canSpeak" class="pill primary big" @click="sayWord(cur.item.char)">🔊 Listen 聽</button>
        <div class="cue">
          <div v-if="finished" class="enword">{{ cur.item.char }}</div>
          <div v-else class="enword hidden" aria-label="hidden word">？</div>
          <div v-if="showMeaning && cur.item.meaning" class="meaning zh">{{ cur.item.meaning }}</div>
        </div>
        <StarBar v-if="finished" :stars="earned" />
      </section>
      <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
      <SpellBoxes ref="boxes" :key="curKey" :word="cur.item.char" mode="spell" :settings="settings" :size="boxSize"
                  @slip="onSpellSlip" @complete="finishSpell" />
      <div class="row actions">
        <template v-if="finished">
          <button v-if="gameReady" class="pill primary big game-btn" @click="playGame">🎮 Play Bubble Blaster! 玩遊戲！</button>
          <template v-else>
            <button v-if="earned < 3" class="pill again primary" @click="again">↺ Again</button>
            <button class="pill" :class="{ primary: earned === 3 }" @click="next">{{ pos >= queue.length - 1 ? 'Finish 完成' : 'Next 下一題 →' }}</button>
          </template>
        </template>
        <template v-else>
          <button v-if="atEnd" class="pill primary" @click="boxes?.check()">Done ✓ 寫好了</button>
          <button class="pill small skip" @click="next">Skip 跳過</button>
        </template>
      </div>
      <p class="muted small">Write with the Apple Pencil straight into each box. 用 Apple Pencil 直接寫在格子裡。</p>
    </main>

    <!-- Run: Chinese -->
    <main v-else-if="phase === 'run' && cur" :class="{ lefty: settings?.handedness === 'left' }">
      <div class="writing">
        <div class="bar" aria-hidden="true"><i :style="{ width: ((pos + (finished ? 1 : 0)) / queue.length * 100) + '%' }"></i></div>
        <WordBoard ref="board" :key="curKey" :chars="cur.chars" :settings="settings" :loader="loader" />
        <div class="strokebar" aria-hidden="true"><i :style="{ width: done / total * 100 + '%' }"></i></div>
      </div>

      <section class="coach">
        <div class="who">
          <button v-if="cur.type === 'word'" class="pill hear" aria-label="Hear the word 聽" @click="sayWord(cur.word.word)">🔊</button>
          <div class="zyrow"><Zhuyin v-for="(z, i) in zhuyinOf(cur)" :key="i" :syl="z" :size="cur.type === 'item' ? 34 : 28" /></div>
          <div v-if="showMeaning" class="mean">{{ cur.type === 'item' ? cur.item.meaning : cur.word.meaning }}</div>
        </div>

        <div v-if="cur.type === 'item'" class="words zh">
          <div v-for="w in cur.item.words" :key="w.id" class="word">
            <button class="pill hear small-hear" aria-label="Hear the word 聽" @click="sayWord(w.word)">🔊</button>
            <div class="w"><span v-for="(x, i) in maskWord(w, cur.item.char)" :key="i"><b v-if="x.target && !finished" class="q">？</b><b v-else-if="x.target">{{ x.c }}</b><template v-else>{{ x.c }}</template></span></div>
          </div>
        </div>

        <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>
        <StarBar v-if="finished" :stars="earned" />

        <div v-if="finished" class="row actions">
          <button v-if="gameReady" class="pill primary big game-btn" @click="playGame">🎮 Play Bubble Blaster! 玩遊戲！</button>
          <template v-else>
            <button v-if="earned < 3" class="pill again" :class="{ primary: earned < 3 }" @click="again">
              ↺ Again<template v-if="redoCount > 0"> · 再寫黃色的字</template>
            </button>
            <button class="pill" :class="{ primary: earned === 3 }" @click="next">{{ pos >= queue.length - 1 ? 'Finish 完成' : 'Next 下一題 →' }}</button>
          </template>
        </div>
        <button v-else class="pill small skip" @click="next">Skip 跳過</button>
      </section>
    </main>

    <!-- Results -->
    <section v-else-if="phase === 'done'" class="card done">
      <h2 class="zh">{{ firstRight === list.length ? '全對！太棒了！ All correct!' : '完成了！ Finished!' }}</h2>
      <p class="big-score">✔ {{ firstRight }} / {{ list.length }} <span class="muted">right at the first try 第一次就寫對</span></p>
      <p v-if="trackDone && runGame" class="muted zh">🏆 All 3 tests done for {{ isEn ? 'this set' : kind === 'char' ? '單字' : '詞語' }}! 三關都完成了！</p>
      <p v-else-if="runGame && !isEn" class="muted zh">Level {{ levelNo(runLevel) }} · {{ LEVEL_NAMES[runLevel] }} ✔
        → next test: Level {{ levelNo(level) }} · {{ LEVEL_NAMES[level] }} 下次更嚴格！</p>
      <template v-if="missed.length">
        <h3 class="zh">再練習 Practise these</h3>
        <div class="missed zh">
          <div v-for="r in missed" :key="key(r.target)" class="miss">
            <span class="ans" :class="{ en: r.target.en }">{{ label(r.target) }}</span>
            <span class="muted" :class="{ zh: r.target.en }">{{ hintOf(r.target) }}</span>
          </div>
        </div>
      </template>
      <div class="row">
        <button v-if="missed.length" class="pill primary" @click="begin(missed.map((r) => r.target), true)">↺ Test the missed ones 再考錯的</button>
        <button class="pill" @click="phase = 'setup'">New test 再考一次</button>
        <router-link :to="isEn ? `/spell/${set.id}` : `/practice/${set.id}`" class="pill">✏️ Practice 練習</router-link>
        <router-link to="/" class="pill">Home</router-link>
      </div>
    </section>

    <RewardGame v-if="game" :seconds="reward.seconds" :items="gameItems" @used="useItem" @close="gameOver" />
  </div>
</template>

<style scoped>
.test { -webkit-user-select: none; user-select: none; padding-bottom: 24px }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(22px, 3.2vw, 32px); color: var(--green) }
.score { font-weight: 600; font-size: 18px; background: var(--card); padding: 8px 16px; min-height: 44px; display: flex; align-items: center; gap: 10px; border-radius: 999px; box-shadow: 0 2px 0 var(--line) }
.till { color: var(--soft); font-size: 15px }
.setup, .done { max-width: 640px; margin: 24px auto; display: flex; flex-direction: column; gap: 16px; align-items: center; text-align: center }
.lead { font-size: 22px; margin: 0 }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line) }
.tab { padding: 8px 18px; min-height: 48px; border-radius: 999px; font-size: 20px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
.check { display: flex; gap: 8px; align-items: center; font-size: 18px; min-height: 44px }
.check input { width: 24px; height: 24px }
.big { min-height: 56px; font-size: 22px; padding: 0 28px }
main { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(280px, 1fr); gap: clamp(16px, 3vw, 36px); padding: 8px max(4vw, 16px) 24px; align-items: start; max-width: 1240px; margin: 0 auto }
.bar, .strokebar { height: 10px; background: var(--line); border-radius: 99px; overflow: hidden; margin: 6px 0 12px }
.bar i, .strokebar i { display: block; height: 100%; background: var(--green); border-radius: 99px; transition: width .25s }
.bar i { background: var(--star) }
.coach { display: flex; flex-direction: column; gap: 16px }
.who { display: flex; align-items: center; gap: 16px; flex-wrap: wrap }
.zyrow { display: flex; gap: 6px; color: var(--green) }
.mean { font-size: clamp(22px, 2.8vw, 32px); line-height: 1.1; font-weight: 600 }
.words { display: grid; gap: 10px }
.word { display: flex; align-items: center; gap: 14px; background: var(--card); border-radius: 14px; padding: 10px 14px }
.w { font-size: 34px; line-height: 1.1; white-space: nowrap }
.w b { color: var(--red); font-weight: 400 }
.w b.q { display: inline-block; width: 1em; text-align: center; border-bottom: 3px dashed var(--red) }
.msg { min-height: 56px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.actions { gap: 12px }
.again { min-height: 56px; font-size: 20px; padding: 0 24px }
.actions .pill { min-height: 56px; font-size: 20px }
.game-btn { animation: pulse 1s ease-in-out infinite alternate }
@keyframes pulse { from { transform: scale(1) } to { transform: scale(1.06) } }
.skip { align-self: flex-start }
.hear { min-width: 56px; min-height: 56px; font-size: 26px; padding: 0; flex: none }
.hear.small-hear { min-width: 44px; min-height: 44px; font-size: 20px }
.big-score { font-size: 28px; font-weight: 600; margin: 0 }
.missed { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center }
.miss { background: var(--card); border-radius: 14px; padding: 8px 14px; display: flex; flex-direction: column; align-items: center; box-shadow: 0 2px 0 var(--line) }
.ans { font-size: 36px; color: var(--red) }
main.lefty { grid-template-columns: minmax(280px, 1fr) minmax(0, 1.25fr) }
main.lefty .writing { order: 2 }
@media (max-width: 820px) {
  main, main.lefty { grid-template-columns: minmax(0, 1fr) }
  main.lefty .writing { order: 0 }
}
@media (prefers-reduced-motion: reduce) { .game-btn { animation: none } }
main.en { display: flex; flex-direction: column; gap: 18px; max-width: 1200px }
.prompt { display: flex; align-items: center; gap: 20px; flex-wrap: wrap }
.cue { flex: 1; display: flex; align-items: baseline; gap: 18px; flex-wrap: wrap }
.enword { font: 600 44px/1.1 Fredoka, system-ui, sans-serif; letter-spacing: 2px }
.enword.hidden { color: var(--line) }
.meaning { font-size: 28px; color: var(--soft) }
.ans.en { font: 600 30px/1.2 Fredoka, system-ui, sans-serif; color: var(--red) }
.small { font-size: 14px; text-align: center }
.level { margin: 0; display: flex; flex-direction: column; gap: 2px; padding: 8px 18px; border-radius: 14px; background: var(--card); border-left: 6px solid #7dbf5a }
.level b { font-size: 20px }
.level[data-lv=normal] { border-left-color: #f2b705 }
.level[data-lv=test] { border-left-color: var(--red) }
.level[data-lv=done] { border-left-color: #f2b705 }
.level[data-lv=en] { border-left-color: var(--green) }
.record { display: flex; flex-direction: column; gap: 8px; width: 100% }
.track { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; background: var(--card); border-radius: 16px; padding: 8px 12px; border: 2px solid transparent; opacity: .75 }
.track.cur { border-color: var(--line); opacity: 1 }
.tname { font-weight: 700; font-size: 18px }
.steps { display: flex; align-items: center; gap: 8px }
.step { display: flex; flex-direction: column; align-items: center; min-width: 76px; padding: 4px 6px; border-radius: 12px; border: 2px dashed var(--line); line-height: 1.15 }
.step b { font-size: 20px; color: var(--soft) }
.step small { font-size: 12px; color: var(--soft) }
.step .sc { font-weight: 700 }
.step.next { border-style: solid; border-color: var(--star) }
.step.done { border-style: solid; color: #fff }
.step.done b, .step.done small { color: #fff }
.step.done[data-lv=gentle], .step.done[data-lv=en] { background: #7dbf5a; border-color: #7dbf5a }
.step.done[data-lv=normal] { background: #d99a00; border-color: #d99a00 }
.step.done[data-lv=test] { background: var(--red); border-color: var(--red) }
.trophy { font-size: 28px; filter: grayscale(1); opacity: .3 }
.trophy.won { filter: none; opacity: 1 }
.lv { font-size: 14px; font-weight: 700; color: #fff; background: #7dbf5a; border-radius: 99px; padding: 2px 10px }
.lv[data-lv=normal] { background: #d99a00 }
.lv[data-lv=test] { background: var(--red) }
.shop { width: 100%; background: var(--card); border-radius: 18px; padding: 14px 16px; box-shadow: 0 2px 0 var(--line) }
.shop h3 { margin: 0 0 10px; display: flex; justify-content: center; align-items: center; gap: 14px; flex-wrap: wrap }
.rings { display: inline-flex; align-items: center; font-weight: 700; color: #b8860b }
.ring { display: inline-block; width: 18px; height: 18px; border-radius: 50%; border: 4px solid #f2b705; box-shadow: inset 0 0 0 1px #c98f00, 0 0 0 1px #c98f00; margin-right: 6px; vertical-align: -3px }
.shelf { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px }
.ware { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 6px; border-radius: 14px; border: 2px solid var(--line) }
.ware.have { border-color: var(--green) }
.ware .icon { font-size: 40px; line-height: 1.1 }
.ware .about { font-size: 14px; line-height: 1.2 }
.ware .pill { min-height: 48px; font-size: 20px; margin-top: 4px }
.got { color: var(--green); font-weight: 700; min-height: 48px; display: flex; align-items: center }
.err { color: var(--red); margin: 8px 0 0 }
.shop p { margin: 8px 0 0 }
@media (max-width: 560px) { .shelf { grid-template-columns: minmax(0, 1fr) } }
</style>
