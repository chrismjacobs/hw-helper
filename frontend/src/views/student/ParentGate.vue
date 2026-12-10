<script setup>
// Parent controls on the child's iPad, behind the 4-digit parent PIN (checked offline against the cached hash).
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import DigitPin from '../../components/DigitPin.vue'
import SettingsForm from '../../components/SettingsForm.vue'
import VoicePicker from '../../components/VoicePicker.vue'
import { offline, saveSettingsOnDevice, signOutDevice } from '../../lib/offline.js'
import { checkPin } from '../../lib/util.js'
import { hardReset } from '../../lib/update.js'
import { post } from '../../api.js'
import { session } from '../../session.js'

const router = useRouter()
const unlocked = ref(false)
const pin = ref('')
const error = ref('')
const draft = ref(offline.bundle ? JSON.parse(JSON.stringify(offline.bundle.settings)) : null)
const hasPin = !!offline.bundle?.parent_pin_hash
const version = __BUILD_TIME__ // eslint-disable-line no-undef

async function tryPin(p) {
  error.value = ''
  if (await checkPin(offline.bundle?.parent_pin_hash, p)) {
    unlocked.value = true
    pin.value = p
  } else {
    error.value = 'Wrong PIN. 密碼錯誤。'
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
  router.replace('/join')
}
</script>

<template>
  <div class="admin">
    <h1>⚙ Parent controls 家長設定</h1>
    <div v-if="!hasPin" class="card">
      <p>No parent PIN has been set yet. Sign in on the parent site, open <b>Account</b>, and set a 4-digit PIN.
        Until then, settings can only be changed from the parent site.</p>
      <div class="row"><router-link to="/" class="pill">← Back</router-link><router-link to="/admin" class="pill">Parent site</router-link></div>
    </div>
    <div v-else-if="!unlocked" class="card gate">
      <p>Enter the parent PIN. 請輸入家長密碼。</p>
      <DigitPin @done="tryPin" />
      <p v-if="error" class="error">{{ error }}</p>
      <router-link to="/" class="pill">← Back</router-link>
    </div>
    <template v-else>
      <VoicePicker :en-lang="draft?.spelling?.voice || 'en-GB'" />
      <SettingsForm v-model="draft" />
      <div class="row" style="margin-top:16px">
        <button class="pill primary" @click="save">Save 儲存</button>
        <router-link to="/" class="pill">Cancel</router-link>
        <button class="pill danger" @click="signOut">Sign this child out</button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <p class="muted">Changes apply on this iPad now and sync to the server when online.</p>
    </template>
    <p class="muted small row">App version {{ version }}
      <button class="pill small" @click="hardReset">Update app</button>
    </p>
  </div>
</template>

<style scoped>
.gate { display: flex; flex-direction: column; align-items: center; gap: 12px }
</style>
