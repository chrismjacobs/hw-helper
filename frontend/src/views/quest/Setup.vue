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
const tplById = (id) => templates.value.find((t) => t.id === id)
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

// Same split as the server: balanced groups in order (10 characters, 4 levels -> 3, 3, 2, 2).
function split(chars, levels) {
  const n = Math.max(1, Math.min(levels, chars.length))
  const base = Math.floor(chars.length / n), extra = chars.length % n
  const out = []
  let i = 0
  for (let k = 0; k < n; k++) { const size = base + (k < extra ? 1 : 0); out.push(chars.slice(i, i + size)); i += size }
  return out
}

const isVocab = (t) => tplById(t.template_id)?.kind === 'vocab'

// Vocab tasks: `count` characters this session; the set is optional and only lets the display show
// the characters (its first `count`) instead of dots.
// The usual evening: Chinese vocab, 10 characters, one per level, 2 minutes each.
const VOCAB_DEFAULT = { count: 10, levels: 10, minutes_per_level: 2 }
const defaultTemplate = () => templates.value.find((t) => t.kind === 'vocab') || templates.value[0]
function newTask(tpl) {
  if (tpl.kind === 'vocab') return { template_id: tpl.id, ...VOCAB_DEFAULT, set_id: null }
  return { template_id: tpl.id, levels: tpl.default_levels, minutes_per_level: tpl.default_minutes_per_level,
           count: null, set_id: null }
}
function changeTemplate(t) {
  const fresh = newTask(tplById(t.template_id))
  Object.assign(t, fresh)
}
function changeSet(t) {
  const s = setById(t.set_id)
  if (s) t.count = s.chars.length
  t.levels = Math.min(t.levels, maxLevels(t))
}
function maxLevels(t) {
  return isVocab(t) ? Math.max(1, Math.min(20, t.count || 1)) : 4
}
// "About 26 minutes in all", plus the time per character for vocab tasks.
function timeNote(t) {
  const levels = Math.min(t.levels, maxLevels(t))
  const total = levels * t.minutes_per_level
  let s = `About ${total} minutes in all`
  if (isVocab(t) && t.count) {
    const per = total / t.count
    s += ` · about ${per >= 10 ? Math.round(per) : Math.round(per * 10) / 10} min per character`
  }
  return s
}
function groups(t) {
  const chars = (setById(t.set_id)?.chars || []).slice(0, t.count)
  while (chars.length < t.count) chars.push(null)
  return split(chars, t.levels).map((g) => g.map((c) => c || '●').join(''))
}
function step(t, key, d, lo, hi) { t[key] = Math.max(lo, Math.min(hi, t[key] + d)) }
// With one character per level, levels follow the count.
function stepCount(t, d) {
  const oneEach = t.levels >= maxLevels(t)
  step(t, 'count', d, 1, 60)
  t.levels = oneEach ? maxLevels(t) : Math.min(t.levels, maxLevels(t))
}

async function load(id) {
  studentId.value = id
  error.value = ''
  detail.value = await get(`/quest/students/${id}`)
  buddy.value = { ...detail.value.profile.buddy }
  let plan = []
  try { plan = JSON.parse(localStorage.getItem(planKey()) || '[]') } catch { /* ignore */ }
  tasks.value = plan.filter((t) => tplById(t.template_id))
  for (const t of tasks.value) { // plans saved before "characters this session" existed
    if (t.set_id && !setById(t.set_id)) t.set_id = null
    if (isVocab(t) && !t.count) t.count = setById(t.set_id)?.chars.length || 10
  }
  if (!tasks.value.length && templates.value.length) tasks.value = [newTask(defaultTemplate())]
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
  if (running.value && !confirm('Homework is already set up or running. Replace it with this list?')) return
  saving.value = true
  error.value = ''
  try {
    const body = tasks.value.map((t) => ({ ...t, levels: Math.min(t.levels, maxLevels(t)) }))
    await post(`/quest/students/${studentId.value}/sessions`, { tasks: body })
    localStorage.setItem(planKey(), JSON.stringify(tasks.value))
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
        <router-link class="back" :to="{ name: 'quest', query: { s: studentId } }">Remote →</router-link>
      </header>
      <p v-if="!students.length && !error" class="q-muted">No children yet: add one on the parent site first.</p>
      <div v-if="students.length > 1" class="kids">
        <button v-for="s in students" :key="s.id" class="kid" :class="{ on: s.id === studentId }"
                @click="router.replace({ query: { s: s.id } }); load(s.id)">{{ s.avatar }} {{ s.nickname }}</button>
      </div>

      <template v-if="detail">
        <div v-for="(t, i) in tasks" :key="i" class="q-card">
          <div class="q-row">
            <QuestIcon :name="tplById(t.template_id)?.icon" :size="22" class="ic" />
            <select v-model="t.template_id" @change="changeTemplate(t)">
              <option v-for="tpl in templates" :key="tpl.id" :value="tpl.id">{{ tpl.name }}</option>
            </select>
            <button class="x" aria-label="Remove task" @click="tasks.splice(i, 1)">×</button>
          </div>
          <div v-if="isVocab(t)" class="q-row steppers">
            <div class="stepper">
              <span>Characters this session</span>
              <button @click="stepCount(t, -1)">−</button>
              <b>{{ t.count }}</b>
              <button @click="stepCount(t, 1)">+</button>
            </div>
          </div>
          <div v-if="isVocab(t)" class="q-row">
            <select v-model="t.set_id" class="zh" aria-label="生字 set (optional)" @change="changeSet(t)">
              <option :value="null">No set: dots on the display</option>
              <option v-for="s in detail.sets" :key="s.id" :value="s.id">Show characters: {{ s.unit ? `L${s.unit} ` : '' }}{{ s.title }}</option>
            </select>
          </div>
          <div class="q-row steppers">
            <div class="stepper">
              <span>Levels</span>
              <button @click="step(t, 'levels', -1, 1, maxLevels(t))">−</button>
              <b>{{ Math.min(t.levels, maxLevels(t)) }}</b>
              <button @click="step(t, 'levels', 1, 1, maxLevels(t))">+</button>
              <button v-if="isVocab(t)" class="small one-each" :disabled="t.levels === maxLevels(t)"
                      @click="t.levels = maxLevels(t)">1 per level</button>
            </div>
            <div class="stepper">
              <span>Minutes per level</span>
              <button @click="step(t, 'minutes_per_level', -1, 1, 60)">−</button>
              <b>{{ t.minutes_per_level }}</b>
              <button @click="step(t, 'minutes_per_level', 1, 1, 60)">+</button>
            </div>
          </div>
          <div v-if="isVocab(t)" class="groups zh">
            <span v-for="(g, k) in groups(t)" :key="k">{{ g }}</span>
          </div>
          <p class="q-muted time-note">{{ timeNote(t) }}</p>
        </div>
        <button class="add" :disabled="tasks.length >= 8" @click="tasks.push(newTask(defaultTemplate()))">+ Add task</button>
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
.ic { color: var(--accent); flex-shrink: 0 }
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
