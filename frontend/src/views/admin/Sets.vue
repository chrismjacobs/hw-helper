<script setup>
import { onMounted, ref } from 'vue'
import { del, get } from '../../api.js'
import { session } from '../../session.js'
import AdminNav from '../../components/AdminNav.vue'

const sets = ref([])
const load = async () => { sets.value = (await get('/sets')).sets }
async function remove(s) {
  if (!confirm(`Delete "${s.title}"? Practice history for it is kept but will no longer show.`)) return
  await del(`/sets/${s.id}`)
  await load()
}
onMounted(load)
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Sets 生字</h1>
    <div class="row">
      <router-link to="/admin/sets/new" class="pill primary">+ New 生字 set</router-link>
      <router-link to="/admin/sets/new?lang=en" class="pill primary">+ New English set</router-link>
      <router-link to="/admin/sets/new?lang=ja" class="pill primary">+ New 日本語 set</router-link>
      <router-link to="/admin/scan" class="pill">📷 From a worksheet photo</router-link>
    </div>
    <table style="margin-top:14px">
      <thead><tr><th>Title</th><th>Unit</th><th>Characters</th><th></th></tr></thead>
      <tbody>
        <tr v-for="s in sets" :key="s.id">
          <td class="zh"><span v-if="s.lang === 'en'" class="badge">EN</span><span v-if="s.lang === 'ja'" class="badge">日本語</span> {{ s.title }} <span v-if="s.shared" class="badge">shared</span></td>
          <td>{{ s.unit ?? '—' }}</td>
          <td :class="s.lang === 'en' ? 'words' : 'zh chars'">{{ s.chars }}</td>
          <td class="row">
            <router-link :to="`/admin/sets/${s.id}`" class="pill small">{{ s.owner_id === session.adult?.id ? 'Edit' : 'View' }}</router-link>
            <button v-if="s.owner_id === session.adult?.id" class="pill small danger" @click="remove(s)">Delete</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.chars { font-size: 22px; letter-spacing: 2px }
.words { font-size: 15px; max-width: 520px }
</style>
