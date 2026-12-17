<script setup>
// Golden ring log: running total, "use rings" for a reward, and every task / fog loss / reward.
// /quest/rings?s=<student id>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { get, post } from '../../api.js'
import QuestIcon from '../../quest/QuestIcon.vue'
import RingIcon from '../../quest/RingIcon.vue'
import '../../quest/quest.css'

const route = useRoute()
const router = useRouter()
const students = ref([])
const studentId = ref(null)
const log = ref(null)
const error = ref('')
const amount = ref(10)
const note = ref('')
const using = ref(false)
const done = ref('')

async function load(id) {
  studentId.value = id
  error.value = ''
  log.value = await get(`/quest/students/${id}/rings`)
}

async function useRings() {
  error.value = ''
  done.value = ''
  if (!note.value.trim()) { error.value = 'Say what the rings are for.'; return }
  if (!confirm(`Use ${amount.value} rings for “${note.value.trim()}”?`)) return
  using.value = true
  try {
    log.value = await post(`/quest/students/${studentId.value}/rings/use`, { amount: amount.value, note: note.value.trim() })
    done.value = `Used ${amount.value} rings ✓`
    note.value = ''
  } catch (e) {
    error.value = e.message
  } finally {
    using.value = false
  }
}

function step(d) { amount.value = Math.max(1, Math.min(log.value?.total || 1, amount.value + d)) }
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`
const day = (iso) => new Date(iso + 'T12:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })

onMounted(async () => {
  try {
    students.value = (await get('/quest/students')).students
    const want = Number(route.query.s) || students.value[0]?.id
    if (want) await load(want)
  } catch (e) { error.value = e.message }
})
</script>

<template>
  <div class="quest-root rings-page">
    <div class="wrap">
      <header class="top">
        <h1>Golden rings</h1>
        <span class="top-links">
          <router-link class="back" :to="{ name: 'quest-setup', query: { s: studentId } }">Setup</router-link>
          <router-link class="back" :to="{ name: 'quest', query: { s: studentId } }">Remote →</router-link>
        </span>
      </header>
      <div v-if="students.length > 1" class="kids">
        <button v-for="s in students" :key="s.id" class="kid" :class="{ on: s.id === studentId }"
                @click="router.replace({ query: { s: s.id } }); load(s.id)">{{ s.avatar }} {{ s.nickname }}</button>
      </div>

      <template v-if="log">
        <section class="q-card total">
          <RingIcon :size="56" />
          <b>{{ log.total }}</b>
          <span class="q-muted">rings to spend</span>
        </section>

        <section class="q-card">
          <h2>Use rings</h2>
          <div class="stepper">
            <span>Rings</span>
            <button :disabled="amount <= 1" @click="step(-5)">−5</button>
            <button :disabled="amount <= 1" @click="step(-1)">−</button>
            <b>{{ amount }}</b>
            <button :disabled="amount >= log.total" @click="step(1)">+</button>
            <button :disabled="amount >= log.total" @click="step(5)">+5</button>
          </div>
          <input v-model="note" maxlength="80" placeholder="What for? e.g. 15 min iPad" aria-label="What the rings are for"
                 @keyup.enter="useRings" />
          <button class="primary" :disabled="using || !log.total || amount > log.total" @click="useRings">
            Use {{ amount }} rings
          </button>
          <p v-if="done" class="q-ok">{{ done }}</p>
          <p v-if="error" class="q-error">{{ error }}</p>
        </section>

        <section class="q-card">
          <h2>Log</h2>
          <p v-if="!log.entries.length" class="q-muted">Nothing yet: rings come from passing levels with time to spare.</p>
          <ul class="log">
            <li v-for="(e, k) in log.entries" :key="k" :class="e.kind">
              <span class="when">{{ day(e.date) }}</span>
              <template v-if="e.kind === 'task'">
                <QuestIcon :name="e.icon" :size="18" class="ic" />
                <span class="what zh">{{ e.name }}<em v-if="e.live"> · now</em>
                  <small>{{ e.levels }}{{ e.levels < e.levels_planned ? `/${e.levels_planned}` : '' }}
                    level{{ e.levels_planned === 1 ? '' : 's' }} · {{ mmss(e.avg_level_s) }} a level</small></span>
              </template>
              <template v-else-if="e.kind === 'fog'">
                <span class="ic">🌫️</span><span class="what">Lost in the fog</span>
              </template>
              <template v-else>
                <span class="ic">🎁</span><span class="what">{{ e.note }}</span>
              </template>
              <b class="amt" :class="{ neg: e.rings < 0 }">{{ e.rings > 0 ? '+' : '' }}{{ e.rings }}</b>
            </li>
          </ul>
        </section>
      </template>
      <p v-else-if="error" class="q-error">{{ error }}</p>
    </div>
  </div>
</template>

<style scoped>
.rings-page { background: var(--bg-remote); min-height: 100vh }
.wrap { max-width: 520px; margin: 0 auto; padding: 16px 16px 40px; display: flex; flex-direction: column; gap: 12px }
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap }
.top-links { display: flex; gap: 16px }
h1 { font-size: 26px; font-weight: 800; margin: 4px 0 }
h2 { font-size: 18px; font-weight: 800; margin: 0 }
.back { color: var(--accent); font-weight: 800; text-decoration: none }
.q-muted { color: var(--text-3); margin: 0; font-size: 14px }
.q-error { color: var(--drift); font-weight: 700; margin: 0 }
.q-ok { color: var(--focus, #3CC6B0); font-weight: 800; margin: 0 }
.kids { display: flex; gap: 8px; flex-wrap: wrap }
.kid { min-height: 44px; padding: 0 14px; border-radius: 14px; border: 1px solid var(--border); background: transparent; color: var(--text-2); font-weight: 800 }
.kid.on { background: var(--card); color: var(--text) }
.q-card { background: var(--card); border: 1px solid var(--border); border-radius: 18px; padding: 14px; display: flex; flex-direction: column; gap: 10px }
.total { flex-direction: row; align-items: center; justify-content: center; gap: 14px; padding: 20px }
.total b { font-size: 56px; font-weight: 900; color: #F5C451; line-height: 1 }
.stepper { display: flex; align-items: center; gap: 8px }
.stepper span { color: var(--text-3); font-size: 14px; font-weight: 700; flex: 1 }
.stepper button { min-width: 44px; height: 44px; border-radius: 12px; border: 1px solid var(--border); background: var(--track); color: var(--text); font-size: 18px; font-weight: 800 }
.stepper button:disabled { opacity: .4 }
.stepper b { min-width: 44px; text-align: center; font-size: 22px }
input { min-height: 44px; border-radius: 12px; border: 1px solid var(--border); background: var(--bg-remote);
  color: var(--text); font: inherit; font-size: 16px; font-weight: 700; padding: 0 10px }
.primary { min-height: 56px; border-radius: 16px; border: none; background: #F5C451; color: #3a2a00; font-size: 18px; font-weight: 900 }
.primary:disabled { opacity: .5 }
.log { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column }
.log li { display: flex; align-items: center; gap: 10px; padding: 10px 0; border-top: 1px solid var(--border) }
.log li:first-child { border-top: none }
.when { width: 82px; flex-shrink: 0; color: var(--text-3); font-size: 13px; font-weight: 700 }
.ic { width: 20px; flex-shrink: 0; color: var(--accent); text-align: center }
.what { flex: 1; font-weight: 800; min-width: 0; overflow-wrap: anywhere }
.what em { font-style: normal; color: var(--accent); font-size: 13px }
.what small { display: block; color: var(--text-3); font-size: 13px; font-weight: 700 }
.amt { font-size: 18px; font-weight: 900; color: #F5C451 }
.amt.neg { color: var(--text-3) }
</style>
