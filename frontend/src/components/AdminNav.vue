<script setup>
import { useRouter } from 'vue-router'
import { post } from '../api.js'
import { session } from '../session.js'

const router = useRouter()
async function logout() {
  await post('/auth/logout')
  session.adult = null
  session.student = null
  router.replace('/admin/login')
}
</script>

<template>
  <nav class="top">
    <router-link to="/admin">Children 學生</router-link>
    <router-link to="/admin/sets">Sets 生字</router-link>
    <router-link to="/admin/decks">Decks 考試</router-link>
    <router-link to="/admin/scan">Scan 掃描</router-link>
    <router-link to="/admin/strokes">Stroke notes 筆順</router-link>
    <router-link to="/quest">Homework Quest</router-link>
    <router-link to="/ja-test">日本語 test</router-link>
    <span style="flex:1"></span>
    <span class="muted" style="align-self:center">{{ session.adult?.email }}</span>
    <button class="pill small" @click="logout">Log out</button>
  </nav>
</template>
