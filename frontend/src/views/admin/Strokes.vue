<script setup>
// Flag characters whose Taiwan MOE stroke order differs from the (mainland-rule) stroke data.
// The note is shown to the child on that character. Optionally paste corrected hanzi-writer JSON.
import { computed, onMounted, ref } from 'vue'
import { del, get, put } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'
import StrokeEditor from '../../components/StrokeEditor.vue'

const editing = ref('') // character open in the stroke editor
function openEditor(c) {
  editing.value = c
  form.value = { char: '', note: '', json: '' }
}
const noteOf = (c) => overrides.value.find((x) => x.char === c)?.note || ''

const overrides = ref([])
const chars = ref('')
const form = ref({ char: '', note: '', json: '' })
const error = ref('')
const msg = ref('')

async function load() {
  overrides.value = (await get('/char-overrides')).overrides
  const sets = (await get('/sets')).sets
  chars.value = [...new Set(sets.map((s) => s.chars).join(''))].join('')
}
const flagged = computed(() => new Set(overrides.value.map((o) => o.char)))

function edit(c) {
  editing.value = ''
  const o = overrides.value.find((x) => x.char === c)
  form.value = { char: c, note: o?.note || '此字筆順在臺灣可能不同，請以課本為準。Taiwan stroke order may differ. Follow the textbook.', json: '' }
}

async function save() {
  error.value = ''
  msg.value = ''
  const body = { note: form.value.note }
  if (form.value.json.trim()) {
    try { body.data = JSON.parse(form.value.json) } catch { error.value = 'Stroke JSON is not valid JSON.'; return }
  }
  try {
    await put(`/char-overrides/${encodeURIComponent(form.value.char)}`, body)
    msg.value = 'Saved. Children see it after their next sync.'
    form.value = { char: '', note: '', json: '' }
    await load()
  } catch (e) { error.value = e.message }
}

async function remove(c) {
  await del(`/char-overrides/${encodeURIComponent(c)}`)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Stroke-order notes 筆順提醒</h1>
    <p class="muted">The stroke data follows mainland rules. Known Taiwan differences: 阝 on the left (3 strokes, not 2, e.g. 隨),
      艹 (4 strokes, not 3, e.g. 著), and 成. Tap a character below to add a notice for the child or to
      <b>redraw its strokes</b> with the Pencil (redraw a stroke, add or delete strokes, change their order).</p>

    <div class="card chars zh">
      <button v-for="c in chars" :key="c" class="ch" :class="{ on: flagged.has(c) }" @click="edit(c)">{{ c }}</button>
    </div>

    <StrokeEditor v-if="editing" :key="editing" :char="editing" :note="noteOf(editing)"
                  @saved="load" @close="editing = ''" />

    <form v-if="form.char" class="card editor" @submit.prevent="save">
      <div class="row" style="justify-content:space-between">
        <h2 class="zh" style="margin:0">{{ form.char }}</h2>
        <button class="pill small primary" type="button" @click="openEditor(form.char)">✏️ Redraw strokes</button>
      </div>
      <label>Notice shown to the child <textarea v-model="form.note" class="zh" rows="2" maxlength="500"></textarea></label>
      <label>Optional: corrected hanzi-writer JSON ({"strokes": [...], "medians": [...]}) <textarea v-model="form.json" rows="3"></textarea></label>
      <div class="row"><button class="pill primary small" type="submit">Save</button><button class="pill small" type="button" @click="form.char = ''">Cancel</button></div>
    </form>
    <p v-if="msg" class="badge ok">{{ msg }}</p>
    <p v-if="error" class="error">{{ error }}</p>

    <table>
      <thead><tr><th>Char</th><th>Notice</th><th>Custom strokes</th><th></th></tr></thead>
      <tbody>
        <tr v-for="o in overrides" :key="o.char">
          <td class="zh" style="font-size:26px">{{ o.char }}</td>
          <td class="zh">{{ o.note }}</td>
          <td>{{ o.has_data ? 'yes' : '—' }}</td>
          <td class="row"><button class="pill small" @click="edit(o.char)">Edit</button><button class="pill small" @click="openEditor(o.char)">Strokes</button><button class="pill small danger" @click="remove(o.char)">Remove</button></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.chars { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px }
.ch { width: 52px; height: 52px; font-size: 28px; border-radius: 10px; background: var(--field); box-shadow: 0 2px 0 var(--line) }
.ch.on { background: var(--stroke); color: #fff }
.editor { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px }
</style>
