<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { post } from '../../api.js'
import { session } from '../../session.js'

const route = useRoute()
const router = useRouter()
const email = ref('')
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
    session.adult = r.adult
    router.replace(route.query.next || '/admin')
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="admin" style="max-width:440px">
    <h1>{{ registering ? 'Create account' : 'Parent / teacher login' }}</h1>
    <form class="card" style="display:flex;flex-direction:column;gap:12px" @submit.prevent="submit">
      <label>Email <input v-model="email" type="email" autocomplete="username" required></label>
      <label>Password <input v-model="password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'" required></label>
      <label v-if="registering">Invite code <input v-model="invite" required></label>
      <button class="pill primary" type="submit">{{ registering ? 'Create account' : 'Log in' }}</button>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
    <p class="row">
      <button class="pill small" @click="registering = !registering">{{ registering ? 'I have an account' : 'I have an invite code' }}</button>
      <router-link to="/join" class="pill small">Child sign-in →</router-link>
    </p>
  </div>
</template>
