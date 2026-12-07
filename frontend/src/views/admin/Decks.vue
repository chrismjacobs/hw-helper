<script setup>
// Decks group sets for a specific writing test and are assigned to groups (families/classes).
import { onMounted, ref } from 'vue'
import { del, get, post, put } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'

const decks = ref([])
const sets = ref([])
const groups = ref([])
const draft = ref({ title: '', test_date: '' })
const error = ref('')

async function load() {
  const [d, s, g] = await Promise.all([get('/decks'), get('/sets'), get('/groups')])
  decks.value = d.decks
  sets.value = s.sets
  groups.value = g.groups
}
async function run(fn) {
  error.value = ''
  try { await fn(); await load() } catch (e) { error.value = e.message }
}

const create = () => run(async () => {
  await post('/decks', { title: draft.value.title, test_date: draft.value.test_date || null })
  draft.value = { title: '', test_date: '' }
})
const save = (d) => run(() => put(`/decks/${d.id}`, { title: d.title, test_date: d.test_date || null, set_ids: d.set_ids }))
const toggleSet = (d, sid) => {
  d.set_ids = d.set_ids.includes(sid) ? d.set_ids.filter((x) => x !== sid) : [...d.set_ids, sid]
  save(d)
}
const toggleGroup = (d, gid) => run(() => post(`/decks/${d.id}/assign`, { group_id: gid, unassign: d.group_ids.includes(gid) }))
const remove = (d) => confirm(`Delete deck "${d.title}"? Sets are kept.`) && run(() => del(`/decks/${d.id}`))
const setTitle = (id) => sets.value.find((s) => s.id === id)?.title || '?'

onMounted(load)
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Decks 考試</h1>
    <p v-if="error" class="error">{{ error }}</p>

    <section v-for="d in decks" :key="d.id" class="card deck">
      <div class="row">
        <input v-model="d.title" class="zh grow" @change="save(d)">
        <label>Test date <input v-model="d.test_date" type="date" @change="save(d)"></label>
        <router-link :to="`/admin/decks/${d.id}/slides`" class="pill small">🖼 Slides</router-link>
        <button class="pill small danger" @click="remove(d)">Delete</button>
      </div>
      <div>
        <b>Sets in this deck</b> <span class="muted">(in order: {{ d.set_ids.map(setTitle).join(' → ') || 'none' }})</span>
        <div class="row chips">
          <button v-for="s in sets" :key="s.id" class="pill small zh" :class="{ primary: d.set_ids.includes(s.id) }" @click="toggleSet(d, s.id)">
            {{ d.set_ids.includes(s.id) ? '✓ ' : '' }}{{ s.title }}
          </button>
        </div>
      </div>
      <div>
        <b>Assigned to</b>
        <div class="row chips">
          <button v-for="g in groups" :key="g.id" class="pill small" :class="{ primary: d.group_ids.includes(g.id) }" @click="toggleGroup(d, g.id)">
            {{ d.group_ids.includes(g.id) ? '✓ ' : '' }}{{ g.name }}
          </button>
          <span v-if="!groups.length" class="muted">Create a group on the Children page first.</span>
        </div>
      </div>
    </section>

    <form class="card row" @submit.prevent="create">
      <input v-model="draft.title" class="zh grow" placeholder="New deck, e.g. 第二次月考" required>
      <label>Test date <input v-model="draft.test_date" type="date"></label>
      <button class="pill primary small" type="submit">+ Add deck</button>
    </form>
  </div>
</template>

<style scoped>
.deck { display: flex; flex-direction: column; gap: 12px; margin-bottom: 14px }
.grow { flex: 1; min-width: 200px; font-size: 20px }
.chips { margin-top: 6px }
</style>
