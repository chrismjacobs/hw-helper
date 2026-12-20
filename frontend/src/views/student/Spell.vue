<script setup>
// English spelling for one set: 抄 Copy (the word shows faintly, 1 star) and 拼 Spell (hear it,
// write it from memory, up to 3 stars). Test mode: Spell only.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SpellBoxes from '../../components/SpellBoxes.vue'
import StarBar from '../../components/StarBar.vue'
import { offline, bestFor, bestOf, recordAttempt } from '../../lib/offline.js'
import { canSpeak, speakEn, spellStars, stopSpeaking } from '../../lib/english.js'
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
const voice = computed(() => settings.value?.spelling?.voice || 'en-GB')

const memKey = `spell:${props.setId}`
const saved = JSON.parse(localStorage.getItem(memKey) || '{}')
const idx = ref(Number.isInteger(saved.idx) ? saved.idx : 0)
const mode = ref(testOnly.value ? 'spell' : saved.mode === 'copy' ? 'copy' : 'spell')
watch([idx, mode], () => localStorage.setItem(memKey, JSON.stringify({ idx: idx.value, mode: mode.value })))

const item = computed(() => items.value[Math.min(idx.value, items.value.length - 1)])
const key = computed(() => `item:${item.value?.id}`)
const atEnd = computed(() => mode.value === 'spell' && settings.value?.spelling?.feedback === 'end')
const showMeaning = computed(() => mode.value === 'copy' || finished.value || settings.value?.spelling?.show_meaning !== false)

const boxes = ref(null)
const finished = ref(false)
const earned = ref(0)
const msg = ref('')
const bad = ref(false)
let started = 0

// Box size: as big as fits one row on an iPad, within limits.
const boxSize = computed(() => {
  const n = (item.value?.char.length || 4) + (atEnd.value ? settings.value?.spelling?.spare || 0 : 0)
  return Math.max(56, Math.min(110, Math.floor((Math.min(window.innerWidth, 1100) - 80) / n) - 12))
})

function say() { if (item.value) speakEn(item.value.char, { lang: voice.value, word: true }) }

function start() {
  finished.value = false
  earned.value = 0
  started = performance.now()
  bad.value = false
  msg.value = mode.value === 'copy'
    ? 'Write over the grey letters, one in each box. 一格寫一個字母，照著寫。'
    : 'Listen, then write the word. One letter in each box. 聽一聽，一格寫一個字母。'
  nextTick(() => { boxes.value?.reset(); say() })
}
watch([item, mode], start)

function onSlip({ hint }) {
  bad.value = true
  msg.value = hint ? 'Look, the letter is showing faintly. 看淡淡的字母。' : 'Not that letter. Try again! 再試一次！'
}

async function onComplete({ mistakes, letters }) {
  finished.value = true
  bad.value = false
  earned.value = mode.value === 'copy' ? 1 : spellStars(mistakes, letters)
  if (mode.value === 'copy') snd.next()
  else snd.fanfare()
  msg.value = mode.value === 'copy' ? 'Good copying! 抄得好！ Now try 拼 Spell.'
    : earned.value === 3 ? '太棒了！ Perfect!'
      : earned.value === 2 ? `Great job! 很不錯！ ${mistakes} slip${mistakes > 1 ? 's' : ''}.`
        : 'You finished it! 再加油！ Try again for more stars.'
  speakEn(item.value.char, { lang: voice.value, word: true })
  await recordAttempt({ targetType: 'item', targetId: item.value.id, mode: mode.value === 'copy' ? 'trace' : 'spell', mistakes, stars: earned.value, durationMs: performance.now() - started })
}

function go(d) {
  stopSpeaking()
  idx.value = (idx.value + d + items.value.length) % items.value.length
}

const totals = computed(() => {
  let got = 0
  for (const it of items.value) got += bestFor(`item:${it.id}`)
  return { got, max: items.value.length * 3 }
})

onMounted(() => {
  if (!set.value) { router.replace('/'); return }
  if (set.value.lang !== 'en') { router.replace(`/practice/${props.setId}`); return }
  const want = Number(route.query.item)
  const at = items.value.findIndex((it) => it.id === want)
  if (at >= 0) idx.value = at
  start()
})
</script>

<template>
  <div v-if="set && item" class="spell">
    <header>
      <div class="left">
        <router-link to="/" class="pill" aria-label="Back">←</router-link>
        <div>
          <h1>{{ set.title }}</h1>
          <div class="muted">⭐ {{ totals.got }} / {{ totals.max }}</div>
        </div>
      </div>
      <router-link :to="`/test/${set.id}`" class="pill zh">📝 測驗 Test</router-link>
      <div v-if="!testOnly" class="tabs zh" role="group" aria-label="Mode">
        <button class="tab" :aria-pressed="mode === 'copy'" @click="mode = 'copy'">抄 Copy</button>
        <button class="tab" :aria-pressed="mode === 'spell'" @click="mode = 'spell'">拼 Spell</button>
      </div>
    </header>

    <nav class="chips" aria-label="Words">
      <button v-for="(it, i) in items" :key="it.id" class="chip" :aria-current="i === idx" @click="idx = i">
        <span>{{ i + 1 }}</span>
        <span class="stars-text"><i>{{ '★'.repeat(bestFor(`item:${it.id}`)) }}</i>{{ '★'.repeat(3 - bestFor(`item:${it.id}`)) }}</span>
      </button>
    </nav>

    <main>
      <section class="prompt card">
        <button v-if="canSpeak" class="pill primary big" @click="say">🔊 Listen 聽</button>
        <div class="cue">
          <div v-if="mode === 'copy' || finished" class="word">{{ item.char }}</div>
          <div v-else class="word hidden" aria-label="hidden word">？</div>
          <div v-if="showMeaning && item.meaning" class="meaning zh">{{ item.meaning }}</div>
        </div>
        <StarBar :stars="finished ? earned : bestOf(key, 'spell')" />
      </section>

      <div class="msg zh" :class="{ bad }" aria-live="polite">{{ msg }}</div>

      <SpellBoxes ref="boxes" :key="item.id + mode" :word="item.char" :mode="mode" :settings="settings" :size="boxSize"
                  @slip="onSlip" @complete="onComplete" />

      <div class="row actions">
        <button class="pill" @click="go(-1)">← Back</button>
        <span class="grow"></span>
        <button v-if="atEnd && !finished" class="pill primary" @click="boxes?.check()">Done ✓ 寫好了</button>
        <button class="pill" @click="start">↺ Again 再一次</button>
        <button class="pill primary" @click="go(1)">Next →</button>
      </div>
      <p class="muted small">Write with the Apple Pencil straight into each box. 用 Apple Pencil 直接寫在格子裡。</p>
    </main>
  </div>
</template>

<style scoped>
.spell { -webkit-user-select: none; user-select: none }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 16px max(4vw, 16px) 8px }
.left { display: flex; align-items: center; gap: 12px }
h1 { margin: 0; font-size: clamp(24px, 3.6vw, 34px); line-height: 1.05; color: var(--green) }
.tabs { display: flex; background: var(--card); border-radius: 999px; padding: 4px; box-shadow: 0 2px 0 var(--line) }
.tab { padding: 8px 18px; min-height: 44px; border-radius: 999px; font-size: 18px }
.tab[aria-pressed=true] { background: var(--green); color: #fff }
.chips { display: flex; gap: 8px; overflow-x: auto; padding: 4px max(4vw, 16px) }
.chip { flex: none; min-height: 44px; padding: 6px 12px; border-radius: 999px; background: var(--card); box-shadow: 0 3px 0 var(--line); display: inline-flex; gap: 6px; align-items: center; font-size: 16px }
.chip[aria-current=true] { background: var(--green); color: #fff; box-shadow: 0 3px 0 var(--deep) }
.chip[aria-current=true] .stars-text { color: rgba(255, 255, 255, .5) }
main { padding: 8px max(4vw, 16px) 24px; max-width: 1200px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px }
.prompt { display: flex; align-items: center; gap: 20px; flex-wrap: wrap }
.big { font-size: 22px; min-height: 64px; padding: 12px 24px }
.cue { flex: 1; display: flex; align-items: baseline; gap: 18px; flex-wrap: wrap }
.word { font: 600 44px/1.1 "Fredoka", system-ui, sans-serif; letter-spacing: 2px }
.word.hidden { color: var(--line) }
.meaning { font-size: 28px; color: var(--soft) }
.msg { min-height: 52px; background: var(--card); border-radius: 16px; padding: 12px 16px; font-size: 18px; border-left: 6px solid var(--star) }
.msg.bad { border-left-color: var(--red) }
.actions { align-items: center }
.grow { flex: 1 }
.small { font-size: 14px; text-align: center }
</style>
