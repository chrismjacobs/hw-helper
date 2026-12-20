<script setup>
// The child's ambient display (focusMode.MD §7). Non-interactive. Designed at 915×412 (a phone in
// landscape) and scaled to fit any screen. Opened with /quest/display/<token>; no login.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../../api.js'
import BuddySvg from '../../quest/BuddySvg.vue'
import QuestIcon from '../../quest/QuestIcon.vue'
import RingIcon from '../../quest/RingIcon.vue'
import { levelClockAt, valuesAt } from '../../quest/extrapolate.js'
import { connectQuest, serverNow, setSnap } from '../../quest/live.js'
import { NOTES } from '../../quest/strings.js'
import { playSfx, preloadSfx, sfx, unlockSfx } from '../../lib/sfx.js'
import '../../quest/quest.css'

const props = defineProps({ token: String })
const W = 915, H = 412
const QUEST_W = W - 28 * 2 - 290 - 28 // width of the right column

const live = connectQuest({ display_token: props.token })
const badLink = ref(false)
const vals = reactive({ fog: 0, earned: 0, shown: 0, rings: 0 })
const clock = ref(null) // the current level's clock: { left_s, rings } (rings for passing it now)
const scale = ref(1)
const shift = reactive({ x: 0, y: 0 })
const now = ref(Date.now())
const celebrating = ref(null)
const seen = new Set()
let timers = []

const snap = computed(() => live.snap)
const tasks = computed(() => snap.value?.tasks || [])
const mode = computed(() => snap.value?.mode || 'idle')
const status = computed(() => snap.value?.status || 'idle')
const blank = computed(() => !snap.value || status.value === 'idle' || status.value === 'ended')

// --- golden rings ---------------------------------------------------------------------------------
// ringsShown is the counter on screen. It follows the balance (vals.rings), except that a level's
// rings count up one by one with a ring sound each, and a ring lost to full fog plays it backwards.
const ringsShown = ref(null)
const ringFx = ref('') // 'gain' | 'loss' (a short pulse on the counter)
const ringDelta = ref('') // "+42" / "−1" next to the counter
let counting = null // the count-up timer while a level's rings wait for the jingle or come in
const JINGLE_S = 3.5 // extra_life.mp3 plays first; the rings start when it ends

function pulse(kind, text) {
  ringFx.value = ''
  ringDelta.value = ''
  requestAnimationFrame(() => { ringFx.value = kind; ringDelta.value = text })
}

function countUp(from, n) {
  clearInterval(counting)
  const sounds = Math.min(n, 60) // a long level's haul still rings for at most a few seconds
  const gap = Math.min(0.13, 5 / sounds) // seconds between ring sounds
  for (let k = 0; k < sounds; k++) playSfx('ring', { volume: 0.55, at: k * gap })
  pulse('gain', `+${n}`)
  let k = 0
  counting = setInterval(() => {
    k += 1
    ringsShown.value = from + Math.round((n * k) / sounds)
    if (k >= sounds) { clearInterval(counting); counting = null }
  }, gap * 1000)
  return sounds * gap // seconds
}

function followRings() {
  const target = vals.rings
  if (ringsShown.value == null) { ringsShown.value = target; return }
  if (counting || target === ringsShown.value) return
  const c = live.snap?.celebrate
  if (target > ringsShown.value && c && !seen.has(c.event_id)) return // the celebration counts these up
  const lost = ringsShown.value - target
  if (lost > 0 && lost <= 3 && vals.fog >= 1) {
    for (let k = 0; k < lost; k++) playSfx('ring', { reverse: true, volume: 0.8, at: k * 0.35 })
    pulse('loss', `−${lost}`)
  }
  ringsShown.value = target // anything else (an undo, a reload) just updates quietly
}

function tick() {
  now.value = Date.now()
  if (!live.snap) return
  const t = serverNow(live)
  Object.assign(vals, valuesAt(live.snap, t))
  clock.value = levelClockAt(live.snap, t)
  followRings()
}

const clockText = computed(() => {
  const s = Math.ceil(clock.value?.left_s ?? 0)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
})

// Celebrations play once, and only when fresh (a reload doesn't replay an old one).
watch(() => live.snap?.celebrate, (c) => {
  tick()
  if (!c || seen.has(c.event_id)) return
  seen.add(c.event_id)
  if (serverNow(live) - c.ts_ms > 8000) { followRings(); return }
  celebrating.value = c
  // Every passed level: the extra-life jingle first, then the time left counts up as rings (if any).
  playSfx('extraLife')
  let took = 0
  if (c.rings > 0) {
    const from = ringsShown.value ?? 0
    counting = setTimeout(() => { counting = null; took = countUp(from, c.rings) }, JINGLE_S * 1000)
    took = JINGLE_S + Math.min(c.rings, 60) * Math.min(0.13, 5 / Math.min(c.rings, 60))
  }
  setTimeout(() => { if (celebrating.value === c) celebrating.value = null }, Math.max(6000, (took + 2) * 1000))
})
// An undo of the celebrated level stops the party.
watch(() => live.snap?.celebrate?.event_id, (id) => {
  if (celebrating.value && celebrating.value.event_id !== id) {
    celebrating.value = null
    clearTimeout(counting); clearInterval(counting); counting = null // no rings for an undone level
    followRings()
  }
})

// During a task (or session) celebration keep showing the finished task for a moment.
const shownTask = computed(() => {
  const c = celebrating.value
  if (c && c.kind !== 'level') return tasks.value.find((t) => t.id === c.task_id)
  return tasks.value.find((t) => t.id === snap.value?.current_task_id)
    || (mode.value === 'done' ? tasks.value[tasks.value.length - 1] : tasks.value[0])
})

const blocks = computed(() => {
  const t = shownTask.value
  if (!t) return []
  const c = celebrating.value
  const isCurrent = t.id === snap.value?.current_task_id
  return Array.from({ length: t.levels }, (_, i) => {
    let state = i < t.levels_done ? 'done' : (isCurrent && i === t.levels_done ? 'current' : 'waiting')
    if (c && (c.kind !== 'level' ? c.task_id === t.id : (c.task_id === t.id && i === c.level - 1))) state = 'gold'
    if (mode.value === 'done' && !c) state = 'done'
    return { state, chars: t.level_chars?.[i] || null }
  })
})

// More than 6 levels (e.g. one character per level) go in two rows of smaller blocks.
const levelCols = computed(() => {
  const n = blocks.value.length || 1
  return n > 6 ? Math.ceil(n / 2) : n
})
const levelGap = computed(() => (blocks.value.length > 6 ? 8 : 12))

function charSize(n) {
  const cols = levelCols.value
  const bw = (QUEST_W - levelGap.value * (cols - 1)) / cols - (cols > 6 ? 10 : 20)
  return Math.max(14, Math.min(34, Math.floor(bw / (n * 1.08))))
}

const isOff = computed(() => mode.value === 'off')
const isPaused = computed(() => mode.value === 'paused')
const recovering = computed(() => mode.value === 'on' && vals.fog > 0.005)
const showMark = computed(() => vals.shown < vals.earned - 0.01)

const pose = computed(() => {
  const c = celebrating.value
  if (c) return c.kind === 'session' ? 'allDone' : 'cheering'
  if (mode.value === 'done') return 'allDone'
  if (isOff.value || isPaused.value) return 'waiting'
  if (recovering.value) return 'determined'
  return 'working'
})

const noteKey = computed(() => {
  const c = celebrating.value
  if (c) return `${c.kind}:${c.event_id}`
  if (blank.value) return 'idle'
  if (status.value === 'setup') return 'setup'
  if (mode.value === 'done') return 'session'
  if (isPaused.value) return 'paused'
  return { waiting: 'waiting', determined: 'recovering' }[pose.value] || 'working'
})
const note = ref('')
let lastNote = ''
watch(noteKey, (key) => {
  const kind = key.split(':')[0]
  const list = NOTES[kind] || NOTES.working
  const options = list.length > 1 ? list.filter((n) => n !== lastNote) : list
  lastNote = options[Math.floor(Math.random() * options.length)]
  note.value = lastNote
    .replace('{name}', snap.value?.buddy?.name || 'Pip')
    .replace('{n}', celebrating.value?.level ?? '')
}, { immediate: true })

const mapNodes = computed(() => tasks.value.map((t) => {
  let state = 'waiting'
  if (t.state === 'done' || t.state === 'skipped') state = 'done'
  else if (t.state === 'current') state = 'current'
  return { id: t.id, icon: t.icon, state }
}))
const allDone = computed(() => mode.value === 'done')

const lostConnection = computed(() => !live.connected && live.disconnectedSince
  && now.value - live.disconnectedSince > 30000)

function fit() {
  scale.value = Math.min(window.innerWidth / W, window.innerHeight / H)
}

// Browsers keep a page silent until it has been tapped once. The page itself ignores taps
// (pointer-events: none), so listen on the window.
function onTap() {
  unlockSfx()
  navigator.wakeLock?.request('screen').catch(() => {})
}

async function heartbeat() {
  try { await api(`/quest/display/${props.token}/heartbeat`, { method: 'POST' }) } catch { /* reconnects */ }
}

onMounted(async () => {
  fit()
  window.addEventListener('resize', fit)
  window.addEventListener('pointerdown', onTap)
  preloadSfx()
  try {
    const r = await api(`/quest/display/${props.token}`)
    if (!live.snap) setSnap(live, r.snapshot)
    tick()
  } catch (e) {
    if (e.status === 404) badLink.value = true
  }
  timers = [
    setInterval(tick, 1000),
    setInterval(heartbeat, 15000),
    // Burn-in: nudge the layout a few px every 2 minutes.
    setInterval(() => { shift.x = Math.round(Math.random() * 8 - 4); shift.y = Math.round(Math.random() * 6 - 3) }, 120000),
  ]
  // Keep the screen awake where the browser allows it (ignored elsewhere).
  try { await navigator.wakeLock?.request('screen') } catch { /* not allowed without a tap */ }
})
onBeforeUnmount(() => {
  timers.forEach(clearInterval)
  clearInterval(counting)
  window.removeEventListener('resize', fit)
  window.removeEventListener('pointerdown', onTap)
  live.close()
})
</script>

<template>
  <div class="quest-root display-page">
    <p v-if="badLink" class="bad-link">This display link is not valid any more. Open the new link from the parent's phone.</p>
    <div v-else class="stage" :style="{ transform: `translate(-50%, -50%) translate(${shift.x}px, ${shift.y}px) scale(${scale})` }">
      <div v-if="!blank" class="display" :class="{ 'is-off': isOff, 'is-recovering': recovering }">
        <aside class="buddy-panel">
          <div class="ring-bank" :class="[ringFx, { lost: ringDelta.startsWith('−') }]" @animationend.self="ringFx = ''">
            <RingIcon :size="30" />
            <b>{{ ringsShown ?? 0 }}</b>
            <span v-if="ringDelta" :key="ringDelta + ringFx" class="ring-delta" @animationend="ringDelta = ''">{{ ringDelta }}</span>
          </div>
          <BuddySvg :pose="pose" :color="snap.buddy.color" :size="220" />
          <div class="buddy-note">{{ note }}</div>
        </aside>
        <main class="quest" :class="{ 'many-levels': blocks.length > 6 }">
          <div class="title-row">
            <h1 class="task-title">{{ status === 'setup' ? 'Getting ready' : (allDone && !celebrating ? 'All done!' : shownTask?.name) }}</h1>
            <!-- Rings for passing this level now: the time left on its clock, one ring per 2 s. -->
            <div v-if="clock && !celebrating" class="pot" :class="{ empty: !clock.rings }">
              <RingIcon :size="22" :dim="!clock.rings" />
              <b>{{ clock.rings }}</b>
              <span>{{ clockText }}</span>
            </div>
          </div>
          <div class="levels" :class="{ 'two-rows': blocks.length > 6 }"
               :style="{ gridTemplateColumns: `repeat(${levelCols}, 1fr)`, gap: levelGap + 'px' }">
            <div v-for="(b, i) in blocks" :key="`${shownTask.id}-${i}`" class="level" :class="b.state">
              <template v-if="b.state === 'current'">
                <div class="level-fill" :style="{ width: vals.shown * 100 + '%' }"></div>
                <div v-show="showMark" class="level-mark" :style="{ left: vals.earned * 100 + '%' }"></div>
              </template>
              <div v-if="b.chars" class="level-chars zh" :style="{ fontSize: charSize(b.chars.length) + 'px' }">
                <template v-for="(ch, k) in b.chars" :key="k">
                  <span v-if="ch">{{ ch }}</span>
                  <i v-else class="dot"></i>
                </template>
              </div>
            </div>
          </div>
          <div class="map">
            <template v-for="(n, i) in mapNodes" :key="n.id">
              <div v-if="i > 0" class="map-link" :class="{ done: n.state !== 'waiting' }"></div>
              <div class="map-node" :class="n.state">
                <QuestIcon v-if="n.state === 'done'" name="tick" :size="22" :width="3" />
                <QuestIcon v-else :name="n.icon" :size="n.state === 'current' ? 26 : 20" />
              </div>
            </template>
            <div class="map-link" :class="{ done: allDone }"></div>
            <div class="map-finish" :class="{ gold: allDone }">
              <QuestIcon name="star" :size="34" :width="2" :fill="allDone ? '#F5C451' : 'none'" />
            </div>
          </div>
          <div class="fog" :style="{ opacity: vals.fog }" aria-hidden="true"></div>
          <div v-if="celebrating" class="confetti" aria-hidden="true">
            <i v-for="k in 18" :key="k" :style="{ left: (k * 53) % 100 + '%', top: (k * 37) % 90 + '%', background: ['#F5C451', '#4DA3FF', '#3CC6B0', '#FF6FA8'][k % 4], transform: `rotate(${k * 41}deg)` }"></i>
          </div>
        </main>
      </div>
      <div v-else class="idle"><span>{{ live.error ? 'Connecting…' : 'Homework Quest' }}</span></div>
    </div>
    <div v-if="lostConnection" class="lost-dot" title="Reconnecting"></div>
    <div v-if="!sfx.ready && !badLink" class="sound-hint">🔇 Tap screen for sound</div>
  </div>
</template>

<style scoped>
.display-page { background: #000; overflow: hidden; pointer-events: none; }
.stage { position: absolute; left: 50%; top: 50%; width: 915px; height: 412px; transform-origin: center; }
.bad-link { color: var(--text-3); text-align: center; margin-top: 30vh; font-size: 20px; padding: 0 20px }
.idle { width: 100%; height: 100%; display: flex; align-items: flex-end; justify-content: center }
.idle span { color: #1A2330; font-size: 14px; font-weight: 700 }
.sound-hint { position: fixed; left: 50%; bottom: 10px; transform: translateX(-50%); padding: 6px 14px;
  border-radius: 999px; background: rgba(255,255,255,.12); color: var(--text-2); font-size: 14px; font-weight: 700 }
.lost-dot { position: fixed; right: 10px; bottom: 10px; width: 10px; height: 10px; border-radius: 50%; background: var(--drift); opacity: .7 }

.display { width: 915px; height: 412px; box-sizing: border-box; padding: 28px; position: relative;
  display: flex; gap: 28px; background: var(--bg-display); border-radius: 24px; overflow: hidden; }
/* The amber off-task border sits above the fog so it stays crisp. */
.display::after { content: ''; position: absolute; inset: 0; border-radius: 24px; pointer-events: none;
  box-shadow: inset 0 0 0 3px var(--drift); opacity: 0; transition: opacity .6s ease; z-index: 2; }
.display.is-off::after { opacity: 1; }
.buddy-panel { width: 290px; flex-shrink: 0; background: var(--panel); border-radius: 24px; position: relative;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; }

/* Golden rings: the bank (top of the buddy panel, never under the fog) and this level's pot. */
.ring-bank { position: absolute; top: 14px; left: 16px; display: flex; align-items: center; gap: 8px;
  padding: 4px 14px 4px 8px; border-radius: 999px; background: rgba(245,196,81,.12); color: var(--gold); }
.ring-bank b { font-size: 26px; font-weight: 900; font-variant-numeric: tabular-nums; }
.ring-bank.gain { animation: ring-gain .5s ease; }
.ring-bank.loss { animation: ring-loss .6s ease; }
.ring-delta { position: absolute; left: 100%; margin-left: 6px; font-size: 20px; font-weight: 900; white-space: nowrap;
  animation: ring-float 1.6s ease forwards; }
.ring-bank.lost .ring-delta { color: var(--drift); }
@keyframes ring-gain { 40% { transform: scale(1.15); background: rgba(245,196,81,.35); } }
@keyframes ring-loss { 30% { transform: translateX(-4px); background: rgba(245,165,36,.35); }
  60% { transform: translateX(4px); } }
@keyframes ring-float { from { opacity: 1; transform: translateY(0); } to { opacity: 0; transform: translateY(-18px); } }

.title-row { display: flex; align-items: center; gap: 16px; min-width: 0; }
.title-row .task-title { flex: 1; min-width: 0; }
.pot { flex-shrink: 0; display: flex; align-items: center; gap: 6px; padding: 6px 14px 6px 10px; border-radius: 999px;
  background: rgba(245,196,81,.14); color: var(--gold); font-weight: 900; }
.pot b { font-size: 24px; font-variant-numeric: tabular-nums; min-width: 1.6em; }
.pot span { font-size: 16px; color: var(--text-3); font-variant-numeric: tabular-nums; }
.pot.empty { background: var(--track); color: var(--text-4); }
.buddy-note { font-size: 18px; font-weight: 700; color: var(--text-2); text-align: center; padding: 0 16px }
.display.is-off .buddy-note { color: var(--drift-soft); }
.quest { flex: 1; min-width: 0; position: relative;
  display: flex; flex-direction: column; justify-content: center; gap: 40px; }
.task-title { margin: 0; font-size: 48px; font-weight: 800; letter-spacing: -0.5px; line-height: 1.1;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.levels { display: grid; gap: 12px; }
.levels.two-rows .level { height: 54px; border-radius: 14px; }
.quest.many-levels { gap: 28px; }
.level { height: 72px; border-radius: 18px; background: var(--track);
  position: relative; overflow: hidden; box-sizing: border-box; transition: background .4s ease; }
.level.done { background: var(--accent); }
.level.current { border: 4px solid var(--accent); background: var(--accent-deep); }
.display.is-off .level.current { border-color: var(--drift); }
.level.gold { background: var(--gold); box-shadow: 0 0 0 5px rgba(245,196,81,.3); }
.level-fill { position: absolute; inset: 0 auto 0 0; background: var(--accent);
  transition: width var(--t-drain) ease; }
.is-recovering .level-fill { transition-duration: var(--t-recover);
  box-shadow: 6px 0 14px rgba(169,210,255,.85); }
.level-mark { position: absolute; top: 8px; bottom: 8px; width: 0;
  border-left: 3px dashed var(--text-2); transition: left var(--t-drain) ease; }
.level-chars { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  gap: 2px; color: var(--text-3); font-weight: 700; line-height: 1; }
.level-chars .dot { width: .45em; height: .45em; margin: 0 .14em; border-radius: 50%; background: currentColor; }
.level.current .level-chars { color: #fff; text-shadow: 0 1px 3px rgba(6,35,63,.9); }
.level.current .level-chars .dot { box-shadow: 0 1px 3px rgba(6,35,63,.9); }
.level.done .level-chars { color: var(--accent-ink); }
.level.gold .level-chars { color: var(--gold-ink); }

.map { height: 64px; display: flex; align-items: center; }
.map-node { flex-shrink: 0; border-radius: 50%; box-sizing: border-box;
  display: flex; align-items: center; justify-content: center;
  width: 40px; height: 40px; background: var(--track); color: var(--text-4); }
.map-node.done { background: var(--accent); color: var(--accent-ink); }
.map-node.current { width: 58px; height: 58px; border: 4px solid var(--accent);
  background: var(--accent-deep); color: var(--accent);
  box-shadow: 0 0 0 6px rgba(77,163,255,.18); }
.display.is-off .map-node.current { border-color: var(--drift); color: var(--drift);
  box-shadow: 0 0 0 6px rgba(245,165,36,.18); }
.map-link { flex: 1; min-width: 12px; height: 0; margin: 0 6px; border-top: 4px dashed #2A3646; }
.map-link.done { border-top: 6px solid var(--accent); border-radius: 3px; }
.map-finish { flex-shrink: 0; color: var(--text-4); display: flex; }
.map-finish.gold { color: var(--gold); }

.fog { position: absolute; inset: -28px -28px -28px -14px; pointer-events: none;
  transition: opacity var(--t-drain) ease;
  background:
    radial-gradient(ellipse 60% 70% at 70% 45%, rgba(176,186,200,.55), rgba(176,186,200,0) 70%),
    radial-gradient(ellipse 55% 60% at 25% 65%, rgba(150,160,176,.50), rgba(150,160,176,0) 70%),
    radial-gradient(ellipse 50% 50% at 50% 20%, rgba(190,198,210,.40), rgba(190,198,210,0) 70%);
  backdrop-filter: blur(5px); -webkit-backdrop-filter: blur(5px);
  /* soft left edge instead of a hard line next to the buddy panel */
  -webkit-mask-image: linear-gradient(to right, transparent, #000 24px);
  mask-image: linear-gradient(to right, transparent, #000 24px); }
.is-recovering .fog { transition-duration: var(--t-recover); }

.confetti { position: absolute; inset: -20px; pointer-events: none; }
.confetti i { position: absolute; width: 10px; height: 16px; border-radius: 2px; opacity: .9; }
</style>
