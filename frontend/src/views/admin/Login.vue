<script setup>
// The landing page: one adult login. From the parent site the adult switches the iPad to child
// mode (and back with the parent PIN). Children on a shared/class iPad use the class code instead.
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { post } from '../../api.js'
import { session } from '../../session.js'

const route = useRoute()
const router = useRouter()
const email = ref(localStorage.getItem('lastEmail') || '')
const password = ref('')
const invite = ref('')
const registering = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  try {
    const r = registering.value
      ? await post('/auth/register', { email: email.value, password: password.value, invite_code: invite.value })
      : await post('/auth/login', { email: email.value, password: password.value })
    localStorage.setItem('lastEmail', email.value.trim())
    session.adult = r.adult
    session.student = null // logging in starts in parent mode
    router.replace(route.query.next || '/admin')
  } catch (e) {
    error.value = e.status === 0 ? 'You are offline. Connect to Wi-Fi to log in. 請連上網路。' : e.message
  }
}
</script>

<template>
  <div class="admin" style="max-width:440px">
    <h1 class="zh" style="color:var(--green)">生字練習</h1>
    <h2>{{ registering ? 'Create account' : 'Log in 登入' }}</h2>
    <form class="card" style="display:flex;flex-direction:column;gap:12px" @submit.prevent="submit">
      <label>Email <input v-model="email" type="email" autocomplete="username" required></label>
      <label>Password <input v-model="password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'" required></label>
      <label v-if="registering">Invite code <input v-model="invite" required></label>
      <button class="pill primary" type="submit">{{ registering ? 'Create account' : 'Log in' }}</button>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
    <p class="row">
      <router-link to="/join" class="pill">🧒 Child sign-in with class code 學生登入</router-link>
      <button class="pill small" @click="registering = !registering">{{ registering ? 'I have an account' : 'I have an invite code' }}</button>
    </p>
  </div>
</template>
