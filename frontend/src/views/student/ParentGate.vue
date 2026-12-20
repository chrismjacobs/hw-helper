<script setup>
// The way out of child mode: the 4-digit parent PIN (checked offline against the cached hash, and
// again on the server when switching to parent mode). Unlocked, it offers the parent site, Homework
// Quest and this child's settings.
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DigitPin from '../../components/DigitPin.vue'
import SettingsForm from '../../components/SettingsForm.vue'
import VoicePicker from '../../components/VoicePicker.vue'
import { offline, saveSettingsOnDevice, signOutDevice } from '../../lib/offline.js'
import { checkPin } from '../../lib/util.js'
import { hardReset } from '../../lib/update.js'
import { post } from '../../api.js'
import { enterParentMode, session } from '../../session.js'

const route = useRoute()
const router = useRouter()
const unlocked = ref(false)
const pin = ref('')
const error = ref('')
const draft = ref(offline.bundle ? JSON.parse(JSON.stringify(offline.bundle.settings)) : null)
const localHash = offline.bundle?.parent_pin_hash
// Signed in as a parent (child mode): the server can check the PIN even before the bundle has it.
const hasPin = !!localHash || !!session.adult
const master = computed(() => !!session.adult?.is_master)
const version = __BUILD_TIME__ // eslint-disable-line no-undef

async function tryPin(p) {
  error.value = ''
  if (localHash) {
    if (!(await checkPin(localHash, p))) { error.value = 'Wrong PIN. 密碼錯誤。'; return }
    pin.value = p
    unlocked.value = true
    // Came here from a parent page: go straight on to it.
    if (route.query.next && session.adult) await toParent(route.query.next)
  } else {
    pin.value = p
    await toParent(route.query.next || '/admin')
  }
}

async function toParent(dest) {
  error.value = ''
  try {
    await enterParentMode(pin.value)
    router.replace(dest)
  } catch (e) {
    error.value = e.status === 0 ? 'Connect to Wi-Fi to open the parent site. 請連上網路。'
      : e.status === 403 ? 'Wrong PIN. 密碼錯誤。' : e.message
  }
}

async function save() {
  error.value = ''
  try {
    await saveSettingsOnDevice(draft.value, pin.value)
    router.push('/')
  } catch (e) {
    error.value = `Could not save: ${e.message}`
  }
}

async function signOut() {
  if (offline.pending && !confirm(`${offline.pending} practice results have not synced yet and will be lost. Sign out anyway?`)) return
  try { await post('/auth/student/logout') } catch { /* offline: still clear the device */ }
  await signOutDevice()
  session.student = null
  router.replace(session.adult ? '/admin' : '/join')
}
</script>

<template>
  <div class="admin">
    <h1>⚙ Parent 家長</h1>
    <div v-if="!hasPin" class="card">
      <p>No parent PIN has been set yet. Log in on the parent site and set a 4-digit PIN on the Children page.
        Until then, settings can only be changed from the parent site.</p>
      <div class="row"><router-link to="/" class="pill">← Back</router-link><router-link to="/login" class="pill">Parent login</router-link></div>
    </div>
    <div v-else-if="!unlocked" class="card gate">
      <p>Enter the parent PIN. 請輸入家長密碼。</p>
      <DigitPin @done="tryPin" />
      <p v-if="error" class="error">{{ error }}</p>
      <router-link to="/" class="pill">← Back</router-link>
    </div>
    <template v-else>
      <div class="card row modes">
        <template v-if="session.adult">
          <button class="pill primary" @click="toParent('/admin')">👤 Parent mode 家長模式</button>
          <button v-if="master" class="pill" @click="toParent('/quest')">🏆 Homework Quest</button>
        </template>
        <router-link v-else to="/login" class="pill">Parent login 家長登入</router-link>
        <router-link to="/" class="pill">🧒 Back to {{ session.student?.nickname || 'child' }}</router-link>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <h2>Settings for {{ session.student?.nickname }}</h2>
      <VoicePicker :en-lang="draft?.spelling?.voice || 'en-GB'" />
      <SettingsForm v-model="draft" />
      <div class="row" style="margin-top:16px">
        <button class="pill primary" @click="save">Save 儲存</button>
        <router-link to="/" class="pill">Cancel</router-link>
        <button class="pill danger" @click="signOut">Sign this child out</button>
      </div>
      <p class="muted">Changes apply on this iPad now and sync to the server when online.</p>
    </template>
    <p class="muted small row">App version {{ version }}
      <button class="pill small" @click="hardReset">Update app</button>
    </p>
  </div>
</template>

<style scoped>
.gate { display: flex; flex-direction: column; align-items: center; gap: 12px }
.modes { gap: 10px; margin-bottom: 12px }
</style>
