<script setup>
// Tonight's homework + buddy + display link (focusMode.MD §8). /quest/setup?s=<student id>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import QRCode from 'qrcode'
import { get, post, put } from '../../api.js'
import BuddySvg from '../../quest/BuddySvg.vue'
import QuestIcon from '../../quest/QuestIcon.vue'
import '../../quest/quest.css'

const route = useRoute()
const router = useRouter()
const students = ref([])
const studentId = ref(null)
const detail = ref(null)
const tasks = ref([])
const buddy = ref({ name: 'Pip', color: '#4DA3FF' })
const error = ref('')
const saving = ref(false)
const copied = ref(false)
const WEEKDAY = new Date().toLocaleDateString('en-GB', { weekday: 'long' })

const templates = computed(() => detail.value?.templates || [])
const setById = (id) => detail.value?.sets.find((s) => s.id === id)
const displayUrl = computed(() => detail.value && location.origin + detail.value.profile.display_path)
const running = computed(() => ['setup', 'active'].includes(detail.value?.snapshot.status))
const planKey = () => `quest-plan-${studentId.value}`

// QR code of the display link, to open it on the other device by scanning.
const qr = ref('')
watch(displayUrl, async (url) => {
  qr.value = url ? await QRCode.toDataURL(url, { width: 280, margin: 1 }) : ''
})

// Fog speed: minutes off task until full fog (it clears 3x faster). Default 2 (one vocab level).
const fogMinutes = computed(() => {
  const rate = detail.value?.profile.settings?.fog_in_per_s
  return rate ? Math.round(1 / (rate * 60)) : 2
})
async function setFog(d) {
  const minutes = Math.max(1, Math.min(30, fogMinutes.value + d))
  try {
    detail.value.profile = (await put(`/quest/students/${studentId.value}/settings`, { fog_full_minutes: minutes })).profile
  } catch (e) { error.value = e.message }
}

// Each task is named by the parent ("L9 生字", "Math p.34"); the name goes into the ring log.
// A 生字 set is optional: the display then shows its characters, one per level.
const ICONS = ['pen', 'book', 'math', 'list', 'star']
const MAX_LEVELS = 20
// The usual evening: Chinese vocab, 10 words, one per level, 2 minutes each.
const DEFAULT_TASK = { name: 'Chinese vocab', icon: 'pen', levels: 10, minutes_per_level: 2, set_id: null }
const newTask = () => ({ ...DEFAULT_TASK })
const recentKey = () => `quest-recent-${studentId.value}`
const recent = ref([]) // last settings per task name, newest first: the name box suggests these
function useRecent(t) {
  const r = recent.value.find((x) => x.name.toLowerCase() === t.name.trim().toLowerCase())
  if (r) Object.assign(t, { ...r, set_id: setById(r.set_id) ? r.set_id : null })
}
function nextIcon(t) { t.icon = ICONS[(ICONS.indexOf(t.icon) + 1) % ICONS.length] }
function timeNote(t) { return `About ${t.levels * t.minutes_per_level} minutes in all` }
// What the display shows per level: the set's characters, one each (● once the set runs out).
function levelChars(t) {
  const chars = setById(t.set_id)?.chars || []
  return Array.from({ length: t.levels }, (_, k) => chars[k] || '●')
}
function changeSet(t) {
  const s = setById(t.set_id)
  if (s) t.levels = Math.max(1, Math.min(MAX_LEVELS, s.chars.length))
}
function step(t, key, d, lo, hi) { t[key] = Math.max(lo, Math.min(hi, t[key] + d)) }

// Plans saved before tasks had names: {template_id, count, ...} -> {name, icon, levels, ...}.
function fromOldPlan(t) {
  if (t.name) return t
  const tpl = templates.value.find((x) => x.id === t.template_id)
  if (!tpl) return null
  return { name: tpl.name, icon: tpl.icon, levels: Math.min(MAX_LEVELS, t.levels || 1),
           minutes_per_level: t.minutes_per_level || 2, set_id: t.set_id || null }
}

async function load(id) {
  studentId.value = id
  error.value = ''
  detail.value = await get(`/quest/students/${id}`)
  buddy.value = { ...detail.value.profile.buddy }
  let plan = []
  try { plan = JSON.parse(localStorage.getItem(planKey()) || '[]') } catch { /* ignore */ }
  try { recent.value = JSON.parse(localStorage.getItem(recentKey()) || '[]') } catch { recent.value = [] }
  tasks.value = plan.map(fromOldPlan).filter(Boolean)
  for (const t of tasks.value) if (t.set_id && !setById(t.set_id)) t.set_id = null
  if (!tasks.value.length) tasks.value = [newTask()]
}

function remember() {
  localStorage.setItem(planKey(), JSON.stringify(tasks.value))
  const names = new Set(tasks.value.map((t) => t.name.trim().toLowerCase()))
  recent.value = [...tasks.value.map((t) => ({ ...t, name: t.name.trim() })),
                  ...recent.value.filter((r) => !names.has(r.name.toLowerCase()))].slice(0, 20)
  localStorage.setItem(recentKey(), JSON.stringify(recent.value))
}

async function saveBuddy() {
  try {
    const r = await put(`/quest/students/${studentId.value}/buddy`, buddy.value)
    detail.value.profile = r.profile
  } catch (e) { error.value = e.message }
}

async function copyLink() {
  try { await navigator.clipboard.writeText(displayUrl.value); copied.value = true; setTimeout(() => (copied.value = false), 1500) } catch { /* ignore */ }
}

async function newLink() {
  if (!confirm('Make a new display link? The old link stops working.')) return
  const r = await post(`/quest/students/${studentId.value}/display-link`)
  detail.value.profile = r.profile
}

async function submit() {
  if (tasks.value.some((t) => !t.name.trim())) { error.value = 'Give each task a name.'; return }
  if (running.value && !confirm('Homework is already set up or running. Replace it with this list?')) return
  saving.value = true
  error.value = ''
  try {
    const body = tasks.value.map((t) => ({ name: t.name.trim(), icon: t.icon, levels: t.levels,
                                           minutes_per_level: t.minutes_per_level, set_id: t.set_id || undefined }))
    await post(`/quest/students/${studentId.value}/sessions`, { tasks: body })
    remember()
    router.push({ name: 'quest', query: { s: studentId.value } })
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    students.value = (await get('/quest/students')).students
    const want = Number(route.query.s) || students.value[0]?.id
    if (want) await load(want)
  } catch (e) { error.value = e.message }
})
</script>

<template>
  <div class="quest-root setup">
    <div class="wrap">
      <header class="top">
        <h1>{{ WEEKDAY }}'s homework</h1>
        <span class="top-links">
          <router-link class="back" :to="{ name: 'quest-rings', query: { s: studentId } }">Rings</router-link>
          <router-link class="back" :to="{ name: 'quest', query: { s: studentId } }">Remote →</router-link>
        </span>
      </header>
      <p v-if="!students.length && !error" class="q-muted">No children yet: add one on the parent site first.</p>
      <div v-if="students.length > 1" class="kids">
        <button v-for="s in students" :key="s.id" class="kid" :class="{ on: s.id === studentId }"
                @click="router.replace({ query: { s: s.id } }); load(s.id)">{{ s.avatar }} {{ s.nickname }}</button>
      </div>

      <template v-if="detail">
        <div v-for="(t, i) in tasks" :key="i" class="q-card">
          <div class="q-row">
            <button class="icon-btn" :aria-label="`Icon: ${t.icon}. Tap to change`" title="Tap to change the icon"
                    @click="nextIcon(t)"><QuestIcon :name="t.icon" :size="22" /></button>
            <input v-model="t.name" class="zh" maxlength="60" placeholder="Task name, e.g. L9 生字"
                   aria-label="Task name" :list="`recent-${i}`" @change="useRecent(t)" />
            <datalist :id="`recent-${i}`">
              <option v-for="r in recent" :key="r.name" :value="r.name" />
            </datalist>
            <button class="x" aria-label="Remove task" @click="tasks.splice(i, 1)">×</button>
          </div>
          <div class="q-row steppers">
            <div class="stepper">
              <span>Levels</span>
              <button @click="step(t, 'levels', -1, 1, MAX_LEVELS)">−</button>
              <b>{{ t.levels }}</b>
              <button @click="step(t, 'levels', 1, 1, MAX_LEVELS)">+</button>
            </div>
            <div class="stepper">
              <span>Minutes per level</span>
              <button @click="step(t, 'minutes_per_level', -1, 1, 60)">−</button>
              <b>{{ t.minutes_per_level }}</b>
              <button @click="step(t, 'minutes_per_level', 1, 1, 60)">+</button>
            </div>
          </div>
          <div class="q-row">
            <select v-model="t.set_id" class="zh" aria-label="生字 set (optional)" @change="changeSet(t)">
              <option :value="null">No 生字 set (optional)</option>
              <option v-for="s in detail.sets" :key="s.id" :value="s.id">Show characters: {{ s.unit ? `L${s.unit} ` : '' }}{{ s.title }}</option>
            </select>
          </div>
          <div v-if="t.set_id" class="groups zh">
            <span v-for="(c, k) in levelChars(t)" :key="k">{{ c }}</span>
          </div>
          <p class="q-muted time-note">{{ timeNote(t) }}</p>
        </div>
        <button class="add" :disabled="tasks.length >= 8" @click="tasks.push(newTask())">+ Add task</button>
        <button class="primary" :disabled="saving || !tasks.length" @click="submit">Ready — go to the remote</button>
        <p v-if="error" class="q-error">{{ error }}</p>

        <section class="q-card">
          <h2>Display</h2>
          <p class="q-muted">Scan this with the camera of the device above the desk (old phone or tablet), or open
            the link on a computer. It needs no login, so keep it private.</p>
          <img v-if="qr" class="qr" :src="qr" alt="QR code of the display link" width="220" height="220" />
          <div class="link-row">
            <code>{{ displayUrl }}</code>
          </div>
          <div class="q-row">
            <button class="small" @click="copyLink">{{ copied ? 'Copied ✓' : 'Copy link' }}</button>
            <a class="small" :href="detail.profile.display_path" target="_blank" rel="noopener">Open</a>
            <button class="small" @click="newLink">New link</button>
          </div>
        </section>

        <section class="q-card">
          <h2>Fog</h2>
          <div class="stepper">
            <span>Full fog after (minutes off task)</span>
            <button @click="setFog(-1)">−</button>
            <b>{{ fogMinutes }}</b>
            <button @click="setFog(1)">+</button>
          </div>
          <p class="q-muted">It clears 3× faster once he's back on task. Changes apply straight away, also to
            homework that's running.</p>
          <p class="q-muted"><b>Golden rings:</b> passing a level turns the time left on its clock into rings
            (1 ring per 2 seconds). Once the fog is full, a ring is lost every 10 seconds until he's back on
            task. Rings carry over from evening to evening.</p>
        </section>

        <section class="q-card buddy">
          <h2>Buddy</h2>
          <div class="buddy-row">
            <BuddySvg :color="buddy.color" :size="120" />
            <div class="buddy-form">
              <input v-model="buddy.name" maxlength="30" aria-label="Buddy name" />
              <div class="swatches">
                <button v-for="c in detail.buddy_colors" :key="c" class="sw" :class="{ on: buddy.color.toUpperCase() === c }"
                        :style="{ background: c }" :aria-label="c" @click="buddy.color = c"></button>
              </div>
              <button class="small" @click="saveBuddy">Looks good!</button>
            </div>
          </div>
        </section>
      </template>
    </div>
  </div>
</template>

<style scoped>
.setup { background: var(--bg-remote); }
.wrap { max-width: 520px; margin: 0 auto; padding: 16px 16px 40px; display: flex; flex-direction: column; gap: 12px }
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap }
h1 { font-size: 26px; font-weight: 800; margin: 4px 0 }
h2 { font-size: 18px; font-weight: 800; margin: 0 0 6px }
.back { color: var(--accent); font-weight: 800; text-decoration: none }
.q-muted { color: var(--text-3); margin: 0 0 8px; font-size: 14px }
.q-error { color: var(--drift); font-weight: 700; margin: 0 }
.kids { display: flex; gap: 8px; flex-wrap: wrap }
.kid { min-height: 44px; padding: 0 14px; border-radius: 14px; border: 1px solid var(--border); background: transparent; color: var(--text-2); font-weight: 800 }
.kid.on { background: var(--card); color: var(--text) }
.q-card { background: var(--card); border: 1px solid var(--border); border-radius: 18px; padding: 14px; display: flex; flex-direction: column; gap: 10px }
.q-row { display: flex; gap: 10px; align-items: center }
.icon-btn { width: 44px; height: 44px; flex-shrink: 0; border-radius: 12px; border: 1px solid var(--border);
  background: transparent; color: var(--accent); display: grid; place-items: center }
.top-links { display: flex; gap: 16px }
select, input { flex: 1; min-height: 44px; border-radius: 12px; border: 1px solid var(--border); background: var(--bg-remote);
  color: var(--text); font: inherit; font-size: 16px; font-weight: 700; padding: 0 10px; min-width: 0 }
.x { width: 44px; height: 44px; border-radius: 12px; border: 1px solid var(--border); background: transparent; color: var(--text-3); font-size: 22px }
.steppers { flex-wrap: wrap }
.stepper { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 200px }
.stepper span { color: var(--text-3); font-size: 14px; font-weight: 700; flex: 1 }
.stepper button { width: 44px; height: 44px; border-radius: 12px; border: 1px solid var(--border); background: var(--track); color: var(--text); font-size: 22px; font-weight: 800 }
.stepper b { width: 28px; text-align: center; font-size: 18px }
.stepper .one-each { width: auto; font-size: 14px; font-weight: 800; background: transparent }
.stepper .one-each:disabled { opacity: .4 }
.groups { display: flex; gap: 8px; flex-wrap: wrap }
.groups span { background: var(--accent-deep); border: 2px solid var(--accent); border-radius: 10px; padding: 2px 10px; font-size: 22px }
.add { min-height: 52px; border-radius: 16px; border: 2px dashed var(--border); background: transparent; color: var(--text-2); font-size: 16px; font-weight: 800 }
.primary { min-height: 60px; border-radius: 18px; border: none; background: var(--accent); color: var(--accent-ink); font-size: 19px; font-weight: 900 }
.primary:disabled, .add:disabled { opacity: .5 }
.small { min-height: 44px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--border); background: transparent;
  color: var(--text-2); font-size: 15px; font-weight: 800; display: inline-flex; align-items: center; text-decoration: none }
.link-row code { display: block; font-size: 12px; color: var(--text-3); word-break: break-all; background: var(--bg-remote); padding: 8px; border-radius: 10px }
.time-note { margin: 0 }
.qr { align-self: center; background: #fff; border-radius: 12px; padding: 8px; image-rendering: pixelated }
.buddy-row { display: flex; gap: 14px; align-items: center }
.buddy-form { flex: 1; display: flex; flex-direction: column; gap: 10px }
.swatches { display: flex; gap: 8px; flex-wrap: wrap }
.sw { width: 40px; height: 40px; border-radius: 50%; border: 3px solid transparent }
.sw.on { border-color: var(--text) }
</style>
