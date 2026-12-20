<script setup>
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { offline, sync, bestFor, bestOf, readyOffline } from '../../lib/offline.js'
import { clauses, keyOf, paraTarget, storyTarget } from '../../lib/reading.js'
import { markTokens, sentences, tokens } from '../../lib/english.js'
import { hasKanji, plainText } from '../../lib/japanese.js'
import { session } from '../../session.js'
import Zhuyin from '../../components/Zhuyin.vue'

const router = useRouter()
const b = computed(() => offline.bundle)
const setsById = computed(() => Object.fromEntries((b.value?.sets || []).map((s) => [s.id, s])))
const ready = computed(() => readyOffline())
const standalone = window.navigator.standalone === true || window.matchMedia('(display-mode: standalone)').matches
const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

function setStars(s) {
  let got = 0
  let max = 0
  for (const it of s.items) {
    got += bestFor(`item:${it.id}`); max += 3
    if (s.lang === 'ja' && hasKanji(it.char) && it.zhuyin) { got += bestOf(`item:${it.id}`, 'read'); max += 3 }
    for (const w of it.words) { got += bestFor(`word:${w.id}`); max += 3 }
  }
  return { got, max }
}

// 課文 exercises: 排 per paragraph that splits into 2+ sentences, 填 per paragraph with 生字,
// and putting the whole story's paragraphs in order.
function readingStars(s) {
  if (s.lang === 'en') return storyStars(s)
  const mains = new Set(s.items.map((it) => it.char))
  const ps = s.reading?.paragraphs || []
  let got = 0
  let max = 0
  ps.forEach((p, n) => {
    const k = keyOf(paraTarget(s.id, n))
    if (clauses(p.text).length >= 2) { got += bestOf(k, 'order'); max += 3 }
    if ([...p.text].some((c) => mains.has(c))) { got += bestOf(k, 'gap'); max += 3 }
  })
  if (ps.length > 1) { got += bestOf(keyOf(storyTarget(s.id)), 'order'); max += 3 }
  return { got, max }
}

// English story: Order per paragraph with 2+ sentences, Fill per paragraph with spelling words.
function storyStars(s) {
  const ps = s.reading?.paragraphs || []
  let got = 0
  let max = 0
  ps.forEach((p, n) => {
    const k = keyOf(paraTarget(s.id, n))
    if (sentences(p.text).length >= 2) { got += bestOf(k, 'order'); max += 3 }
    if (markTokens(tokens(p.text), s.items).some(Boolean)) { got += bestOf(k, 'gap'); max += 3 }
  })
  if (ps.length > 1) { got += bestOf(keyOf(storyTarget(s.id)), 'order'); max += 3 }
  return { got, max }
}

const practicePath = (s) => ({ en: `/spell/${s.id}`, ja: `/japanese/${s.id}?tab=write` }[s.lang] || `/practice/${s.id}`)
const storyPath = (s) => ({ en: `/story/${s.id}`, ja: `/japanese/${s.id}?tab=story` }[s.lang] || `/reading/${s.id}`)
const LANG_BADGE = { en: 'EN', ja: '日本語' }

function daysUntil(d) {
  if (!d) return null
  const ms = new Date(d + 'T00:00:00') - new Date(new Date().toDateString())
  return Math.round(ms / 86400000)
}

async function download() {
  await sync()
  if (offline.signedOut) router.replace('/join')
}

onMounted(async () => {
  if (session.student && b.value && b.value.student.id !== session.student.id) {
    // A different child signed in on this device: start from a clean bundle.
    const { signOutDevice } = await import('../../lib/offline.js')
    await signOutDevice()
  }
  await sync()
  if (offline.signedOut) router.replace('/join')
})
</script>

<template>
  <div class="home">
    <header>
      <div class="me">
        <span class="avatar">{{ b?.student.avatar || session.student?.avatar }}</span>
        <div>
          <h1 class="zh">{{ b?.student.nickname || session.student?.nickname }}</h1>
          <div class="muted">{{ b?.student.group_name }}</div>
        </div>
      </div>
      <div class="row">
        <span v-if="offline.syncing" class="badge">Syncing…</span>
        <span v-else-if="ready" class="badge ok">Ready offline ✓</span>
        <span v-else-if="offline.audioMissing && offline.online" class="badge">Saving sounds… {{ offline.audioMissing }}</span>
        <button v-if="!ready || offline.pending" class="pill" :disabled="!offline.online || offline.syncing" @click="download">
          ⬇ Download for offline
        </button>
        <span v-if="offline.pending" class="badge">{{ offline.pending }} to sync</span>
        <span v-if="!offline.online" class="badge">Offline</span>
      </div>
    </header>

    <p v-if="isIOS && !standalone" class="card tip">
      📲 On iPad: tap <b>Share</b> → <b>Add to Home Screen</b>. The app then works without Wi-Fi and keeps the child's stars safe.
      加到主畫面，沒有網路也能練習。
    </p>
    <p v-if="offline.error" class="error">{{ offline.error }}</p>

    <div v-if="!b" class="card">
      <p v-if="offline.online">Loading practice… 載入中</p>
      <p v-else>Connect to Wi-Fi once to download practice. 請先連上網路。</p>
    </div>
    <div v-else-if="!b.decks.length" class="card">
      <p class="zh">還沒有作業。 No practice has been assigned yet. Ask a parent or teacher to assign a deck.</p>
    </div>

    <section v-for="d in b?.decks || []" :key="d.id" class="deck">
      <h2 class="zh">{{ d.title }}
        <span v-if="daysUntil(d.test_date) !== null && daysUntil(d.test_date) >= 0" class="badge">
          {{ daysUntil(d.test_date) === 0 ? 'Test today! 今天考試' : `${daysUntil(d.test_date)} days to test · 還有 ${daysUntil(d.test_date)} 天` }}
        </span>
      </h2>
      <div class="sets">
        <div v-for="sid in d.set_ids.filter((id) => setsById[id])" :key="sid" class="setwrap">
          <router-link :to="practicePath(setsById[sid])" class="set" :class="{ en: setsById[sid].lang === 'en' }">
            <div class="title" :class="{ zh: setsById[sid].lang !== 'en' }">
              <span v-if="LANG_BADGE[setsById[sid].lang]" class="badge lang">{{ LANG_BADGE[setsById[sid].lang] }}</span>{{ setsById[sid].title }}
            </div>
            <div v-if="setsById[sid].lang === 'en'" class="chars">{{ setsById[sid].items.length }} spelling words · 拼字</div>
            <div v-else-if="setsById[sid].lang === 'ja'" class="chars ja" lang="ja">{{ setsById[sid].items.map((it) => it.zhuyin || it.char).slice(0, 8).join('・') }}</div>
            <div v-else class="chars zh">
              <Zhuyin v-for="it in setsById[sid].items.slice(0, 8)" :key="it.id" :syl="it.zhuyin" :size="14" />
            </div>
            <div class="score">⭐ {{ setStars(setsById[sid]).got }} / {{ setStars(setsById[sid]).max }}</div>
          </router-link>
          <router-link v-if="setsById[sid].reading" :to="storyPath(setsById[sid])" class="story-link" :class="{ zh: setsById[sid].lang !== 'en' }">
            <template v-if="setsById[sid].lang === 'ja'">📖 おはなし {{ plainText(setsById[sid].reading.title) }}</template>
            <template v-else>
              📖 {{ setsById[sid].lang === 'en' ? 'Story' : '課文' }} {{ setsById[sid].reading.title }}
              <span class="score">⭐ {{ readingStars(setsById[sid]).got }} / {{ readingStars(setsById[sid]).max }}</span>
            </template>
          </router-link>
          <router-link v-if="['zh', 'en'].includes(setsById[sid].lang || 'zh')" :to="`/test/${sid}`" class="story-link zh">📝 測驗 Test</router-link>
        </div>
      </div>
    </section>

    <footer class="row">
      <router-link to="/parent" class="pill">⚙ Parent 家長</router-link>
      <router-link to="/join" class="pill">👥 Switch 換人</router-link>
      <span v-if="offline.lastSync" class="muted small">Synced {{ new Date(offline.lastSync).toLocaleString() }}</span>
    </footer>
  </div>
</template>

<style scoped>
.home { max-width: 1100px; margin: 0 auto; padding: 16px max(4vw, 16px) 40px }
header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px }
.me { display: flex; align-items: center; gap: 14px }
.avatar { font-size: 56px; line-height: 1 }
h1 { margin: 0; color: var(--green); font-size: 34px }
h2 { font-size: 26px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap }
.tip { margin: 16px 0 }
.sets { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px }
.setwrap { display: flex; flex-direction: column; gap: 8px }
.story-link { display: flex; align-items: center; gap: 8px; min-height: 52px; padding: 10px 18px; border-radius: 16px; background: var(--card); color: var(--word); font-size: 19px; font-weight: 600; text-decoration: none; box-shadow: 0 3px 0 var(--line) }
.story-link .score { margin: 0 0 0 auto; color: var(--ink); font-size: 16px; white-space: nowrap }
.story-link:active { transform: translateY(3px); box-shadow: 0 1px 0 var(--line) }
.set { flex: 1; display: flex; flex-direction: column; gap: 8px; background: var(--card); border-radius: 18px; padding: 18px; min-height: 140px; text-decoration: none; color: var(--ink); box-shadow: 0 4px 0 var(--line) }
.set:active { transform: translateY(3px); box-shadow: 0 1px 0 var(--line) }
.title { font-size: 24px; font-weight: 700; color: var(--green) }
.lang { margin-right: 8px; vertical-align: middle; font-size: 13px; background: var(--word); color: #fff }
.chars { display: flex; gap: 6px; flex-wrap: wrap; color: var(--soft) }
.score { margin-top: auto; font-weight: 600; font-size: 18px }
footer { margin-top: 32px }
.small { font-size: 13px }
</style>
