<script setup>
// Parent's live remote (focusMode.MD §8): one thumb, no navigation. /quest?s=<student id>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { get, post } from '../../api.js'
import QuestIcon from '../../quest/QuestIcon.vue'
import { levelClockAt, valuesAt } from '../../quest/extrapolate.js'
import RingIcon from '../../quest/RingIcon.vue'
import { connectQuest, serverNow, setSnap } from '../../quest/live.js'
import { REMOTE } from '../../quest/strings.js'
import '../../quest/quest.css'

const route = useRoute()
const router = useRouter()
const students = ref([])
const studentId = ref(null)
const live = ref(null)
const vals = reactive({ fog: 0, focus_s: 0, drift_s: 0, rings: 0 })
const clock = ref(null) // this level: { left_s, rings for passing it now }
const clockText = computed(() => {
  const s = Math.ceil(clock.value?.left_s ?? 0)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
})
const now = ref(Date.now())
const busy = ref(false)
const error = ref('')
const hold = ref(0) // 0..1 progress of the hold-to-end
let holdTimer = null
let tickTimer = null
let wakeLock = null

const snap = computed(() => live.value?.snap)
const mode = computed(() => snap.value?.mode)
const status = computed(() => snap.value?.status || 'idle')
const tasks = computed(() => snap.value?.tasks || [])
const current = computed(() => tasks.value.find((t) => t.id === snap.value?.current_task_id))
const taskIndex = computed(() => tasks.value.findIndex((t) => t.id === current.value?.id))
const lastLevel = computed(() => current.value && current.value.levels_done + 1 >= current.value.levels)
const displayLive = computed(() => {
  const seen = snap.value?.presence?.display_last_seen_ms
  return !!seen && live.value && serverNow(live.value) - seen < 40000
})
const focusPct = computed(() => {
  const total = vals.focus_s + vals.drift_s
  return total > 0 ? Math.round((vals.focus_s / total) * 100) : 100
})
const mins = (s) => Math.round(s / 60)

function tick() {
  now.value = Date.now()
  if (!live.value?.snap) return
  const t = serverNow(live.value)
  Object.assign(vals, valuesAt(live.value.snap, t))
  clock.value = levelClockAt(live.value.snap, t)
}

async function act(type, payload = {}) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  navigator.vibrate?.(15)
  try {
    const r = await post(`/quest/students/${studentId.value}/actions`, { type, payload })
    setSnap(live.value, r.snapshot)
    tick()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

const toggle = () => act('mode_set', { to: mode.value === 'on' ? 'off' : 'on' })
// A break: everything stops, including the level's ring clock. Resume goes back to on or off task.
const pause = () => act('mode_set', { to: 'paused' })
const resume = () => act('mode_set', { to: snap.value?.resume_to || 'on' })
const levelDone = () => act('level_done', { session_task_id: current.value?.id })
const nextTask = () => act('task_skipped', { session_task_id: current.value?.id })

function holdStart() {
  const t0 = Date.now()
  clearInterval(holdTimer)
  holdTimer = setInterval(() => {
    hold.value = Math.min(1, (Date.now() - t0) / 1000)
    if (hold.value >= 1) { holdEnd(); act('session_ended') }
  }, 30)
}
function holdEnd() { clearInterval(holdTimer); hold.value = 0 }

async function connect(id) {
  live.value?.close()
  studentId.value = id
  live.value = connectQuest({ student_id: id })
  const d = await get(`/quest/students/${id}`)
  if (!live.value.snap) setSnap(live.value, d.snapshot)
  tick()
}

onMounted(async () => {
  try {
    students.value = (await get('/quest/students')).students
  } catch (e) { error.value = e.message; return }
  const want = Number(route.query.s) || students.value[0]?.id
  if (want) await connect(want)
  tickTimer = setInterval(tick, 1000)
  try { wakeLock = await navigator.wakeLock?.request('screen') } catch { /* optional */ }
})
onBeforeUnmount(() => {
  clearInterval(tickTimer)
  clearInterval(holdTimer)
  live.value?.close()
  wakeLock?.release?.().catch(() => {})
})

function pick(id) {
  router.replace({ query: { s: id } })
  connect(id)
}
</script>

<template>
  <div class="quest-root remote">
    <div class="wrap">
      <p v-if="!students.length && !error" class="q-muted">Loading…</p>
      <div v-if="students.length > 1" class="kids">
        <button v-for="s in students" :key="s.id" class="kid" :class="{ on: s.id === studentId }" @click="pick(s.id)">
          {{ s.avatar }} {{ s.nickname }}
        </button>
      </div>

      <template v-if="snap">
        <header class="head">
          <div>
            <div class="crumb">
              <template v-if="current">Task {{ taskIndex + 1 }} of {{ tasks.length }} · Level {{ current.levels_done + 1 }} of {{ current.levels }}</template>
              <template v-else-if="status === 'active'">All tasks done</template>
              <template v-else>{{ snap.student.nickname }}</template>
            </div>
            <h1 class="title">{{ current?.name || (status === 'setup' ? 'Ready to start' : status === 'active' ? 'All done!' : 'No homework running') }}</h1>
            <div v-if="current" class="pips">
              <i v-for="k in current.levels" :key="k" :class="{ done: k <= current.levels_done, cur: k === current.levels_done + 1 }"></i>
            </div>
          </div>
          <div class="presence" :class="{ live: displayLive }"><i></i>{{ displayLive ? 'Display live' : 'Display offline' }}</div>
        </header>

        <!-- idle: nothing running -->
        <div v-if="status === 'idle'" class="empty">
          <p>Set up tonight's homework, then start it here.</p>
          <router-link class="big-btn level link" :to="{ name: 'quest-setup', query: { s: studentId } }">Tonight's homework</router-link>
        </div>

        <!-- set up, not started -->
        <template v-else-if="status === 'setup'">
          <button class="toggle on" :disabled="busy" @click="act('session_started')">
            <QuestIcon name="pencil" :size="48" />
            <span class="toggle-title">START</span>
            <span class="toggle-sub">{{ tasks.length }} task{{ tasks.length === 1 ? '' : 's' }} tonight</span>
          </button>
          <router-link class="small-btn link" :to="{ name: 'quest-setup', query: { s: studentId } }">Change tonight's tasks</router-link>
        </template>

        <!-- running -->
        <template v-else>
          <button v-if="mode === 'on' || mode === 'off'" class="toggle" :class="mode" :disabled="busy" @click="toggle">
            <QuestIcon :name="mode === 'on' ? 'pencil' : 'cloud'" :size="48" />
            <span class="toggle-title">{{ REMOTE[mode].title }}</span>
            <span class="toggle-sub">{{ REMOTE[mode].sub }}</span>
            <span class="fog-row">
              <span>Fog</span>
              <span class="fog-meter"><span :style="{ width: vals.fog * 100 + '%' }"></span></span>
              <span>{{ Math.round(vals.fog * 100) }}%</span>
            </span>
          </button>
          <button v-else-if="mode === 'paused'" class="toggle paused" :disabled="busy" @click="resume">
            <QuestIcon name="pause" :size="48" />
            <span class="toggle-title">{{ REMOTE.paused.title }}</span>
            <span class="toggle-sub">{{ REMOTE.paused.sub }}{{ snap.resume_to === 'off' ? ' (off task)' : '' }}</span>
            <span class="toggle-sub small">Time, fog and rings are on hold</span>
          </button>
          <div v-else class="toggle done">
            <QuestIcon name="star" :size="56" fill="#F5C451" />
            <span class="toggle-title">ALL DONE</span>
            <span class="toggle-sub">Hold End to finish the evening</span>
          </div>

          <div class="big-row">
            <button class="big-btn level" :disabled="busy || !current" @click="levelDone">
              {{ lastLevel ? 'Task done!' : `Level ${current ? current.levels_done + 1 : ''} done` }}
            </button>
          </div>
          <div class="small-row">
            <button class="small-btn" :disabled="busy || !snap.can_undo" @click="act('undo')">Undo</button>
            <button v-if="mode === 'paused'" class="small-btn pause" :disabled="busy" @click="resume">Resume</button>
            <button v-else class="small-btn pause" :disabled="busy || (mode !== 'on' && mode !== 'off')" @click="pause">Pause</button>
            <button class="small-btn" :disabled="busy || !current" @click="nextTask">Next task</button>
            <button class="small-btn end" @pointerdown="holdStart" @pointerup="holdEnd" @pointerleave="holdEnd" @pointercancel="holdEnd">
              <span class="hold" :style="{ width: hold * 100 + '%' }"></span><span>Hold to end</span>
            </button>
          </div>
          <div class="rings">
            <span class="bank"><RingIcon :size="20" /> {{ vals.rings }} rings</span>
            <span v-if="clock">This level: <b>{{ clock.rings }}</b> if done now · {{ clockText }} left</span>
            <span v-if="mode === 'off' && vals.fog >= 1" class="warn">Full fog: a ring lost every 10 s</span>
          </div>
          <footer class="stats">Focused {{ mins(vals.focus_s) }} min · Drifted {{ mins(vals.drift_s) }} min · {{ focusPct }}% on task</footer>
        </template>
      </template>

      <p v-if="error" class="q-error">{{ error }}</p>
      <nav class="foot-links">
        <router-link :to="{ name: 'quest-setup', query: { s: studentId } }">Setup</router-link>
        <router-link :to="{ name: 'quest-rings', query: { s: studentId } }">Rings</router-link>
        <router-link to="/admin">Parent site</router-link>
      </nav>
    </div>
  </div>
</template>

<style scoped>
.remote { background: var(--bg-remote); }
.wrap { max-width: 480px; min-height: 100%; margin: 0 auto; box-sizing: border-box; padding: 16px 16px 12px;
  display: flex; flex-direction: column; gap: 12px; }
.q-muted { color: var(--text-3) }
.q-error { color: var(--drift); margin: 0; font-weight: 700 }
.kids { display: flex; gap: 8px; flex-wrap: wrap }
.kid { min-height: 44px; padding: 0 14px; border-radius: 14px; border: 1px solid var(--border); background: transparent; color: var(--text-2); font-weight: 800 }
.kid.on { background: var(--card); color: var(--text) }

.head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px }
.crumb { font-size: 13px; color: var(--text-3); font-weight: 700 }
.title { font-size: 24px; font-weight: 800; margin: 2px 0 6px; line-height: 1.2 }
.pips { display: flex; gap: 6px; max-width: 100% }
.pips i { flex: 0 1 22px; min-width: 6px; height: 8px; border-radius: 4px; background: var(--track-2) }
.pips i.done { background: var(--accent) }
.pips i.cur { background: var(--accent-deep); box-shadow: inset 0 0 0 2px var(--accent) }
.presence { display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; color: var(--text-3); white-space: nowrap; padding-top: 2px }
.presence i { width: 9px; height: 9px; border-radius: 50%; background: var(--text-4) }
.presence.live { color: var(--live) }
.presence.live i { background: var(--live) }

.toggle { flex: 1; min-height: 300px; width: 100%; border: none; border-radius: 28px; font: inherit;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
  transition: background .25s ease; touch-action: manipulation; -webkit-tap-highlight-color: transparent }
.toggle.on    { background: var(--toggle-on); color: var(--text); }
.toggle.off   { background: var(--drift);     color: var(--drift-ink); }
.toggle.done  { background: var(--card);      color: var(--text); }
.toggle.paused { background: var(--card);     color: var(--text-2); }
.toggle-sub.small { font-size: 14px; opacity: .7 }
.toggle-title { font-size: 38px; font-weight: 900; letter-spacing: 1px; }
.toggle-sub   { font-size: 17px; font-weight: 700; opacity: .85; }
.fog-row { display: flex; align-items: center; gap: 10px; width: 80%; margin-top: 14px; font-size: 14px; font-weight: 800 }
.fog-meter { flex: 1; height: 10px; border-radius: 5px; background: rgba(0,0,0,.25); overflow: hidden; }
.fog-meter span { display: block; height: 100%; background: currentColor; opacity: .8 }

.big-row { display: flex; gap: 12px }
.big-btn { flex: 1; height: 96px; border-radius: 22px; border: none; font: inherit; font-size: 20px; font-weight: 800; }
.big-btn.level { background: var(--gold); color: var(--gold-ink); }
.big-btn:disabled { opacity: .45 }
.link { display: flex; align-items: center; justify-content: center; text-decoration: none }
.small-row { display: flex; gap: 10px }
.small-btn { flex: 1; height: 48px; border-radius: 14px; border: 1px solid var(--border); position: relative; overflow: hidden;
  background: transparent; color: var(--text-2); font: inherit; font-size: 15px; font-weight: 800; }
.small-btn:disabled { opacity: .4 }
.small-btn.end { touch-action: none; user-select: none; -webkit-user-select: none }
.small-btn .hold { position: absolute; inset: 0 auto 0 0; background: rgba(245,165,36,.35) }
.small-btn span:last-child { position: relative }
.rings { display: flex; justify-content: center; align-items: center; gap: 14px; flex-wrap: wrap;
  color: var(--text-2); font-size: 14px; font-weight: 700 }
.rings .bank { display: flex; align-items: center; gap: 6px; color: var(--gold); font-size: 16px; font-weight: 900 }
.rings b { color: var(--gold) }
.rings .warn { color: var(--drift) }
.stats { text-align: center; color: var(--text-3); font-size: 14px; font-weight: 700 }
.empty { flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 16px; color: var(--text-2); text-align: center }
.foot-links { display: flex; justify-content: center; gap: 20px; font-size: 14px }
.foot-links a { color: var(--text-3) }
</style>
