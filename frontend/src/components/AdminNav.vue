<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { get, post, put } from '../api.js'
import { enterChildMode, session } from '../session.js'

const router = useRouter()
const master = computed(() => !!session.adult?.is_master)
const picking = ref(null) // list of the adult's children while choosing one
const newPin = ref('')
const error = ref('')

async function logout() {
  await post('/auth/logout')
  session.adult = null
  session.student = null
  router.replace('/login')
}

async function openChildMode() {
  error.value = ''
  try {
    const { groups } = await get('/groups')
    picking.value = groups.flatMap((g) => g.students)
  } catch (e) {
    error.value = e.message
    picking.value = []
  }
}

async function setPin() {
  error.value = ''
  try {
    const r = await put('/auth/parent-pin', { pin: newPin.value })
    session.adult = r.adult
    newPin.value = ''
  } catch (e) { error.value = e.message }
}

async function go(s) {
  error.value = ''
  try {
    if (await enterChildMode(s.id)) router.replace('/')
  } catch (e) { error.value = e.message }
}
</script>

<template>
  <div>
  <nav class="top">
    <router-link to="/admin">Children 學生</router-link>
    <template v-if="master">
      <router-link to="/admin/sets">Sets 生字</router-link>
      <router-link to="/admin/decks">Decks 考試</router-link>
      <router-link to="/admin/scan">Scan 掃描</router-link>
      <router-link to="/admin/strokes">Strokes 筆順</router-link>
      <router-link to="/quest">Homework Quest</router-link>
      <router-link to="/ja-test">日本語 test</router-link>
    </template>
    <span style="flex:1"></span>
    <button class="pill small primary" @click="openChildMode">▶ Child mode 學生模式</button>
    <span class="muted" style="align-self:center">{{ session.adult?.email }}</span>
    <button class="pill small" @click="logout">Log out</button>
  </nav>

  <div v-if="picking" class="modal" @click.self="picking = null">
    <div class="card sheet">
      <template v-if="!session.adult?.has_parent_pin">
        <h2>Set a parent PIN first</h2>
        <p class="muted">You will need this 4-digit PIN to get back to parent mode from child mode.</p>
        <form class="row" @submit.prevent="setPin">
          <input v-model="newPin" inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="off" placeholder="4 digits" required>
          <button class="pill primary small" type="submit">Save PIN</button>
        </form>
      </template>
      <template v-else>
        <h2>Who is practising? 誰要練習？</h2>
        <p v-if="!picking.length" class="muted">Add a child on the Children page first.</p>
        <div class="people">
          <button v-for="s in picking" :key="s.id" class="person" @click="go(s)">
            <span class="av">{{ s.avatar }}</span><span class="zh">{{ s.nickname }}</span>
          </button>
        </div>
        <p class="muted small">To come back, tap ⚙ Parent on the child's screen and enter your PIN.</p>
      </template>
      <p v-if="error" class="error">{{ error }}</p>
      <button class="pill" @click="picking = null">Cancel</button>
    </div>
  </div>
  </div>
</template>

<style scoped>
.modal { position: fixed; inset: 0; background: #0006; display: grid; place-items: center; padding: 16px; z-index: 20 }
.sheet { max-width: 520px; width: 100%; display: flex; flex-direction: column; gap: 12px; align-items: center; text-align: center }
.people { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 12px; width: 100% }
.person { background: var(--card); border-radius: 18px; padding: 14px 8px; box-shadow: 0 4px 0 var(--line); display: flex; flex-direction: column; align-items: center; gap: 6px; font-size: 20px; min-height: 44px }
.av { font-size: 48px; line-height: 1 }
</style>
