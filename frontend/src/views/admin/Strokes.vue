<script setup>
// Flag characters whose Taiwan MOE stroke order differs from the (mainland-rule) stroke data.
// The note is shown to the child on that character. Optionally paste corrected hanzi-writer JSON.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { del, get, put } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'
import StrokeEditor from '../../components/StrokeEditor.vue'
import StrokeGlyph from '../../components/StrokeGlyph.vue'

const route = useRoute()
const isHanzi = (c) => /^[㐀-鿿豈-﫿]$/.test(c)

const editing = ref('') // character open in the stroke editor
async function openEditor(c) {
  if (!isHanzi(c)) return
  editing.value = c
  form.value = { char: '', note: '', json: '' }
  await nextTick()
  document.querySelector('.stroke-editor')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
const noteOf = (c) => overrides.value.find((x) => x.char === c)?.note || ''
const other = ref('') // any character, e.g. one that is only in a word

const overrides = ref([])
const sets = ref([]) // Chinese sets: { id, title, unit, chars: [...] }
const form = ref({ char: '', note: '', json: '' })
const error = ref('')
const msg = ref('')

async function load() {
  overrides.value = (await get('/char-overrides')).overrides
  sets.value = (await get('/sets')).sets
    .filter((s) => (s.lang || 'zh') === 'zh')
    .map((s) => ({ ...s, chars: [...new Set([...(s.chars || '')].filter(isHanzi))],
                   wordChars: [...new Set([...(s.word_chars || '')].filter(isHanzi))] }))
    .filter((s) => s.chars.length)
}
function openOther() {
  const c = [...other.value.trim()].find(isHanzi)
  if (c) { openEditor(c); other.value = '' }
}
// Opened from Edit set (✏️ 筆順): /admin/strokes?char=國
watch(() => route.query.char, (c) => { if (c) openEditor(String(c)) }, { immediate: true })
const flagged = computed(() => new Set(overrides.value.map((o) => o.char)))
// Characters with redrawn strokes: char -> stroke paths (drawn in the list instead of the font).
const custom = computed(() => Object.fromEntries(overrides.value.filter((o) => o.strokes).map((o) => [o.char, o.strokes])))
const customChars = computed(() => Object.keys(custom.value))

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
      艹 (4 strokes, not 3, e.g. 著), and 成. Tap a character to <b>redraw its strokes</b> with the Pencil
      (redraw a stroke, add or delete strokes, change their order), or to add a notice for the child.
</p>
    <p class="legend">
      <span class="ch mini custom">✏️</span> strokes redrawn (shown with the new strokes)
      <span class="ch mini on">字</span> notice only
    </p>

    <div class="card sets">
      <div v-if="customChars.length" class="set">
        <div class="set-title">Redrawn strokes 已修改</div>
        <div class="chars zh">
          <button v-for="c in customChars" :key="c" class="ch custom" :class="{ cur: editing === c }" :aria-label="c" @click="openEditor(c)">
            <StrokeGlyph :strokes="custom[c]" :size="34" />
          </button>
        </div>
      </div>
      <div v-for="s in sets" :key="s.id" class="set">
        <div class="set-title zh">{{ s.unit ? `L${s.unit} · ` : '' }}{{ s.title }}</div>
        <div class="chars zh">
          <button v-for="c in s.chars" :key="c" class="ch" :aria-label="c"
                  :class="{ custom: custom[c], on: !custom[c] && flagged.has(c), cur: editing === c }" @click="openEditor(c)">
            <StrokeGlyph v-if="custom[c]" :strokes="custom[c]" :size="34" />
            <template v-else>{{ c }}</template>
          </button>
        </div>
        <template v-if="s.wordChars.length">
          <div class="sub">In the 詞語</div>
          <div class="chars zh">
            <button v-for="c in s.wordChars" :key="c" class="ch small-ch" :aria-label="c"
                    :class="{ custom: custom[c], on: !custom[c] && flagged.has(c), cur: editing === c }" @click="openEditor(c)">
              <StrokeGlyph v-if="custom[c]" :strokes="custom[c]" :size="28" />
              <template v-else>{{ c }}</template>
            </button>
          </div>
        </template>
      </div>
      <form class="row other" @submit.prevent="openOther">
        <label>Any other character (e.g. one only in a 詞語)
          <input v-model="other" class="zh" maxlength="4" placeholder="字" style="width:90px">
        </label>
        <button class="pill small" type="submit" :disabled="!other.trim()">Open</button>
      </form>
    </div>

    <div v-if="editing" class="stroke-editor">
      <StrokeEditor :key="editing" :char="editing" :note="noteOf(editing)" @saved="load" @close="editing = ''" />
      <button class="pill small" @click="edit(editing)">Notice for the child{{ noteOf(editing) ? ' (has one)' : '' }}…</button>
    </div>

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
          <td><StrokeGlyph v-if="o.strokes" :strokes="o.strokes" :size="34" /><template v-else>—</template></td>
          <td class="row"><button class="pill small" @click="edit(o.char)">Edit</button><button class="pill small" @click="openEditor(o.char)">Strokes</button><button class="pill small danger" @click="remove(o.char)">Remove</button></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.sets { display: flex; flex-direction: column; gap: 14px; margin-bottom: 14px }
.set-title { font-weight: 700; margin-bottom: 6px }
.chars { display: flex; flex-wrap: wrap; gap: 8px }
.ch.cur { outline: 3px solid var(--green) }
.sub { color: var(--soft); font-size: 14px; margin: 8px 0 4px }
.ch.small-ch { width: 44px; height: 44px; font-size: 24px }
.ch { position: relative; display: grid; place-items: center }
.ch.custom { background: #fff3e4; box-shadow: 0 0 0 3px var(--stroke) inset, 0 2px 0 var(--line) }
.ch.custom::after { content: '✏️'; position: absolute; top: -8px; right: -8px; font-size: 14px }
.legend { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: var(--soft); margin-top: -6px }
.ch.mini { width: 30px; height: 30px; font-size: 16px; border-radius: 8px }
.ch.mini.custom::after { content: none }
.other { align-items: flex-end; gap: 10px }
.stroke-editor { margin-bottom: 14px }
.ch { width: 52px; height: 52px; font-size: 28px; border-radius: 10px; background: var(--field); box-shadow: 0 2px 0 var(--line) }
.ch.on { background: var(--stroke); color: #fff }
.editor { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px }
</style>
