<script setup>
// Slide / presentation view of a deck (CLAUDE.md §11: format to be confirmed).
// Data-driven: one slide per main character — large 田字格 with zhuyin on the right, the words in
// small 田字格 with zhuyin and English glosses, and a practice row (2 grey trace + 3 empty boxes).
// Renders on screen (arrow keys / swipe) and prints one slide per page (Print → Save as PDF).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../../api.js'
import Zhuyin from '../../components/Zhuyin.vue'

const props = defineProps({ id: { type: String, required: true } })
const deck = ref(null)
const i = ref(0)
const print = () => window.print()

const slides = computed(() => {
  if (!deck.value) return []
  const out = [{ kind: 'title', title: deck.value.title, test_date: deck.value.test_date, sets: deck.value.sets }]
  for (const s of deck.value.sets.filter((x) => (x.lang || 'zh') === 'zh')) for (const item of s.items) out.push({ kind: 'char', set: s.title, item })
  return out
})

function key(e) {
  if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') i.value = Math.min(i.value + 1, slides.value.length - 1)
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') i.value = Math.max(i.value - 1, 0)
}
let x0 = null
const touchStart = (e) => { x0 = e.touches[0].clientX }
const touchEnd = (e) => {
  if (x0 === null) return
  const dx = e.changedTouches[0].clientX - x0
  if (Math.abs(dx) > 50) key({ key: dx < 0 ? 'ArrowRight' : 'ArrowLeft' })
  x0 = null
}

onMounted(async () => {
  deck.value = (await get(`/decks/${props.id}`)).deck
  window.addEventListener('keydown', key)
})
onBeforeUnmount(() => window.removeEventListener('keydown', key))
</script>

<template>
  <div class="slides-page">
    <div class="toolbar no-print">
      <router-link to="/admin/decks" class="pill small">← Decks</router-link>
      <button class="pill small" @click="i = Math.max(i - 1, 0)">‹</button>
      <span>{{ i + 1 }} / {{ slides.length }}</span>
      <button class="pill small" @click="i = Math.min(i + 1, slides.length - 1)">›</button>
      <button class="pill small primary" @click="print">Print / PDF</button>
    </div>

    <div class="deck-view" @touchstart.passive="touchStart" @touchend.passive="touchEnd">
      <section v-for="(s, n) in slides" :key="n" class="slide" :class="{ current: n === i }">
        <template v-if="s.kind === 'title'">
          <div class="title-slide zh">
            <h1>{{ s.title }}</h1>
            <p v-if="s.test_date" class="date">考試日期 {{ s.test_date }}</p>
            <p class="sets">{{ s.sets.map((x) => x.title).join('　·　') }}</p>
          </div>
        </template>
        <template v-else>
          <div class="char-slide zh">
            <div class="main">
              <div class="big tian"><span>{{ s.item.char }}</span></div>
              <Zhuyin :syl="s.item.zhuyin" :size="44" class="mainzy" />
            </div>
            <div class="side">
              <div class="setname">{{ s.set }}</div>
              <div class="gloss">{{ s.item.meaning }}</div>
              <div v-for="w in s.item.words" :key="w.id" class="wordrow">
                <div class="cells">
                  <div v-for="(c, k) in [...w.word]" :key="k" class="cell">
                    <div class="small tian"><span :class="{ hl: c === s.item.char }">{{ c }}</span></div>
                    <Zhuyin :syl="w.zhuyin[k] || ''" :size="16" />
                  </div>
                </div>
                <div class="wgloss">{{ w.meaning }}</div>
              </div>
            </div>
            <div class="practice">
              <div v-for="k in 5" :key="k" class="small tian"><span v-if="k <= 2" class="trace">{{ s.item.char }}</span></div>
            </div>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.slides-page { min-height: 100vh; background: #e9e4d6; padding: 12px }
.toolbar { display: flex; gap: 10px; align-items: center; justify-content: center; margin-bottom: 12px }
.deck-view { display: flex; justify-content: center }
.slide { display: none; width: min(96vw, calc((100vh - 90px) * 16 / 9)); aspect-ratio: 16 / 9; background: #fffdf6; color: #22302a; border-radius: 12px; box-shadow: 0 10px 30px #0002; padding: 3.2% 4%; overflow: hidden; container-type: inline-size }
.slide.current { display: block }
.title-slide { height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center }
.title-slide h1 { font-size: 9cqw; color: #2f7d5a; margin: 0 }
.date { font-size: 3cqw; color: #e8770e }
.sets { font-size: 2.6cqw; color: #5d6b63 }
.char-slide { height: 100%; display: grid; grid-template-columns: auto 1fr; grid-template-rows: 1fr auto; gap: 2.5cqw 4cqw }
.main { display: flex; align-items: center; gap: 1.5cqw }
.mainzy { color: #2f7d5a; font-size: 3.4cqw !important }
.tian { position: relative; border: .35cqw solid #2f7d5a; background: #fffdf6 linear-gradient(#b9dcc9, #b9dcc9) center / 100% 1px no-repeat; display: grid; place-items: center }
.tian::after { content: ''; position: absolute; left: 50%; top: 0; bottom: 0; border-left: 1px dashed #b9dcc9 }
.tian span { position: relative; z-index: 1; line-height: 1 }
.big { width: 25cqw; height: 25cqw }
.big span { font-size: 20cqw }
.small { width: 6.4cqw; height: 6.4cqw; border-width: .22cqw }
.small span { font-size: 4.8cqw }
.hl { color: #c8463a }
.side { display: flex; flex-direction: column; gap: 1.6cqw; justify-content: center }
.setname { color: #5d6b63; font-size: 1.6cqw }
.gloss { font-size: 3.4cqw; font-weight: 700; font-family: Fredoka, system-ui }
.wordrow { display: flex; align-items: center; gap: 2cqw }
.cells { display: flex; gap: .6cqw }
.cell { display: flex; align-items: center; gap: .2cqw }
.cell :deep(.syl) { font-size: 1.3cqw !important }
.wgloss { font-size: 2.1cqw; color: #5d6b63; font-family: Fredoka, system-ui }
.practice { grid-column: 1 / -1; display: flex; gap: 1.2cqw }
.practice .small { width: 9cqw; height: 9cqw }
.practice span { font-size: 7cqw }
.trace { color: #d0d0d0 }
@media print {
  @page { size: landscape; margin: 0 }
  .no-print { display: none }
  .slides-page { background: none; padding: 0 }
  .deck-view { display: block }
  .slide { display: block; width: 100vw; height: 100vh; aspect-ratio: auto; border-radius: 0; box-shadow: none; page-break-after: always; break-after: page }
}
</style>
