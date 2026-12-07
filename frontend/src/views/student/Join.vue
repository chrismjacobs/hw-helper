<script setup>
// Shared iPad sign-in: class join code → tap your avatar → optional picture PIN.
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { get, post } from '../../api.js'
import { offline, signOutDevice, sync } from '../../lib/offline.js'
import { session } from '../../session.js'
import PicturePin from '../../components/PicturePin.vue'

const route = useRoute()
const router = useRouter()
const code = ref(localStorage.getItem('joinCode') || '')
const group = ref(null)
const students = ref([])
const chosen = ref(null)
const error = ref(route.query.bad ? 'That login link is no longer valid. Ask a parent for a new QR code.' : '')
const busy = ref(false)

async function lookup() {
  error.value = ''
  busy.value = true
  try {
    const r = await get(`/auth/join/${encodeURIComponent(code.value.trim().toUpperCase())}`)
    group.value = r.group
    students.value = r.students
    localStorage.setItem('joinCode', code.value.trim().toUpperCase())
  } catch (e) {
    error.value = e.status === 0 ? 'You are offline. Connect to Wi-Fi to sign in. 請連上網路。' : e.message
  } finally {
    busy.value = false
  }
}

async function signIn(pin) {
  error.value = ''
  if (offline.pending && offline.bundle?.student.id !== chosen.value.id) {
    await sync()
    if (offline.pending && !confirm(`${offline.pending} practice results have not synced yet and will be lost. Switch anyway?`)) return
  }
  try {
    const r = await post('/auth/student/pin', { join_code: code.value.trim().toUpperCase(), student_id: chosen.value.id, pin })
    if (offline.bundle?.student.id !== r.student.id) await signOutDevice()
    session.student = r.student
    await sync()
    router.replace('/')
  } catch (e) {
    error.value = e.message
  }
}

function pick(s) {
  chosen.value = s
  if (!s.has_pin) signIn(null)
}

onMounted(() => { if (code.value) lookup() })
</script>

<template>
  <div class="join">
    <h1 class="zh">生字練習</h1>

    <div v-if="!group" class="card step">
      <label class="zh" for="code">班級代碼 Class code</label>
      <input id="code" v-model="code" class="code" maxlength="8" autocapitalize="characters" autocomplete="off" @keyup.enter="lookup">
      <button class="pill primary" :disabled="busy || code.trim().length < 4" @click="lookup">Next →</button>
    </div>

    <div v-else-if="!chosen || !chosen.has_pin" class="step">
      <h2 class="zh">{{ group.name }} — 你是誰？ Who are you?</h2>
      <div class="people">
        <button v-for="s in students" :key="s.id" class="person" @click="pick(s)">
          <span class="av">{{ s.avatar }}</span><span class="zh">{{ s.nickname }}</span>
        </button>
      </div>
      <button class="pill small" @click="group = null">← Different code</button>
    </div>

    <div v-else class="step">
      <h2 class="zh">{{ chosen.avatar }} {{ chosen.nickname }}：請按你的密碼 Tap your 4 pictures</h2>
      <PicturePin @done="signIn" />
      <button class="pill small" @click="chosen = null">← Back</button>
    </div>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p class="muted adult"><router-link to="/admin/login">Parent / teacher login 家長／老師登入</router-link></p>
  </div>
</template>

<style scoped>
.join { max-width: 760px; margin: 0 auto; padding: 32px 20px; display: flex; flex-direction: column; align-items: center; gap: 18px; text-align: center }
h1 { color: var(--green); font-size: 44px; margin: 0 }
.step { display: flex; flex-direction: column; align-items: center; gap: 16px }
.code { font: 600 34px/1 Fredoka, system-ui; letter-spacing: 8px; text-align: center; width: 260px; padding: 12px; border: 3px solid var(--line); border-radius: 14px; background: var(--paper); color: var(--ink); text-transform: uppercase }
.people { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 14px; width: 100% }
.person { background: var(--card); border-radius: 18px; padding: 16px 8px; box-shadow: 0 4px 0 var(--line); display: flex; flex-direction: column; align-items: center; gap: 6px; font-size: 20px; min-width: 130px }
.av { font-size: 54px; line-height: 1 }
.adult { margin-top: 24px }
</style>
