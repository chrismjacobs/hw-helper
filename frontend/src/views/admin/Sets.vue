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
      <router-link to="/admin/sets/new" class="pill primary">+ New set</router-link>
      <router-link to="/admin/scan" class="pill">📷 From a worksheet photo</router-link>
    </div>
    <table style="margin-top:14px">
      <thead><tr><th>Title</th><th>Unit</th><th>Characters</th><th></th></tr></thead>
      <tbody>
        <tr v-for="s in sets" :key="s.id">
          <td class="zh">{{ s.title }} <span v-if="s.shared" class="badge">shared</span></td>
          <td>{{ s.unit ?? '—' }}</td>
          <td class="zh chars">{{ s.chars }}</td>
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
</style>
