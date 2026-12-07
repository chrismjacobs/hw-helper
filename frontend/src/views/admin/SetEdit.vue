<script setup>
// Add/edit a set. Plain text inputs: on iPad, Scribble turns Apple Pencil handwriting into
// Traditional Chinese. Zhuyin is suggested automatically and always editable (polyphones!).
// Also the review screen for worksheet scans (?fromScan=<id>): nothing is saved until confirmed.
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { get, post, put } from '../../api.js'
import { session } from '../../session.js'
import AdminNav from '../../components/AdminNav.vue'

const props = defineProps({ id: { type: String, default: null } })
const route = useRoute()
const router = useRouter()
const s = ref(null)
const error = ref('')
const msg = ref('')
const saving = ref(false)
const options = ref({}) // char → zhuyin options from pypinyin
const scanNotes = ref('')

const readOnly = computed(() => s.value && s.value.owner_id && s.value.owner_id !== session.adult?.id)
const isHanzi = (c) => /[㐀-鿿豈-﫿]/.test(c)

function blankItem() { return { char: '', zhuyin: '', meaning: '', words: [blankWord(), blankWord()] } }
function blankWord() { return { word: '', zhuyin: [], meaning: '' } }

async function suggest(text) {
  const r = await post('/zhuyin', { text })
  for (const c of r.chars) options.value[c.char] = c.options
  return r.chars.map((c) => c.zhuyin)
}

async function onChar(item) {
  item.char = [...item.char.trim()].slice(-1).join('')
  if (isHanzi(item.char) && !item.zhuyin) item.zhuyin = (await suggest(item.char))[0]
}

async function onWord(w) {
  w.word = w.word.trim()
  const chars = [...w.word]
  if (!chars.length || !chars.every(isHanzi)) return
  if (w.zhuyin.length !== chars.length || w.zhuyin.some((z) => !z)) w.zhuyin = await suggest(w.word)
}

function move(list, i, d) {
  const j = i + d
  if (j < 0 || j >= list.length) return
  ;[list[i], list[j]] = [list[j], list[i]]
}

function fromScan(ex) {
  scanNotes.value = ex.notes || ''
  return {
    title: ex.title || '新單元',
    unit: /^\d+$/.test(ex.unit || '') ? +ex.unit : null,
    shared: false,
    items: (ex.items || []).map((i) => ({
      char: i.char, zhuyin: i.zhuyin, meaning: i.meaning, uncertain: i.uncertain,
      words: (i.words || []).map((w) => ({ word: w.word, zhuyin: w.zhuyin, meaning: w.meaning, uncertain: w.uncertain, note: w.note })),
    })),
  }
}

async function save() {
  error.value = ''
  saving.value = true
  const payload = {
    title: s.value.title, unit: s.value.unit === '' || s.value.unit == null ? null : +s.value.unit, shared: !!s.value.shared,
    items: s.value.items.filter((i) => i.char).map((i) => ({
      id: i.id, char: i.char, zhuyin: i.zhuyin, meaning: i.meaning,
      words: i.words.filter((w) => w.word).map((w) => ({ id: w.id, word: w.word, zhuyin: w.zhuyin, meaning: w.meaning })),
    })),
  }
  try {
    const r = props.id ? await put(`/sets/${props.id}`, payload) : await post('/sets', payload)
    msg.value = 'Saved ✓'
    s.value = r.set // carries the new item/word ids, so later saves update in place
    if (!props.id) router.replace(`/admin/sets/${r.set.id}`)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  if (props.id) {
    s.value = (await get(`/sets/${props.id}`)).set
  } else if (route.query.fromScan) {
    const scan = (await get(`/scans/${route.query.fromScan}`)).scan
    s.value = fromScan(scan.extracted || {})
  } else {
    s.value = { title: '', unit: null, shared: false, items: [blankItem()] }
  }
})
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>{{ props.id ? 'Edit set' : route.query.fromScan ? 'Review scanned worksheet' : 'New set' }}</h1>
    <div v-if="route.query.fromScan" class="card warn">
      <p><b>Check everything before saving.</b> Children's handwriting is often ambiguous and some words may have been written in zhuyin. Items marked ⚠ were uncertain.</p>
      <p v-if="scanNotes" class="zh">{{ scanNotes }}</p>
    </div>

    <template v-if="s">
      <div class="card row meta">
        <label class="grow">Title 標題 <input v-model="s.title" class="zh" maxlength="200" :disabled="readOnly"></label>
        <label>Unit 單元 <input v-model="s.unit" type="number" min="0" style="width:100px" :disabled="readOnly"></label>
        <label class="check"><input v-model="s.shared" type="checkbox" :disabled="readOnly"> Share with other adults</label>
      </div>

      <div v-for="(item, i) in s.items" :key="item.id || 'n' + i" class="card item" :class="{ uncertain: item.uncertain }">
        <div class="row">
          <label>生字 <input v-model="item.char" class="char zh" maxlength="2" :disabled="readOnly" @change="onChar(item)"></label>
          <label>注音
            <input v-model="item.zhuyin" class="zh" :list="'zy-' + item.char" style="width:120px" :disabled="readOnly">
            <datalist :id="'zy-' + item.char"><option v-for="o in options[item.char] || []" :key="o" :value="o" /></datalist>
          </label>
          <label class="grow">Meaning <input v-model="item.meaning" maxlength="200" :disabled="readOnly"></label>
          <div v-if="!readOnly" class="row tools">
            <button class="pill small" title="Move up" @click="move(s.items, i, -1)">↑</button>
            <button class="pill small" title="Move down" @click="move(s.items, i, 1)">↓</button>
            <button class="pill small danger" @click="s.items.splice(i, 1)">✕</button>
          </div>
          <span v-if="item.uncertain" class="badge">⚠ check</span>
        </div>

        <div v-for="(w, j) in item.words" :key="w.id || 'w' + j" class="row word" :class="{ uncertain: w.uncertain }">
          <label>詞語 <input v-model="w.word" class="zh wordin" maxlength="8" :disabled="readOnly" @change="onWord(w)"></label>
          <div class="zys">
            <label v-for="(c, k) in [...w.word]" :key="k">{{ c }}
              <input v-model="w.zhuyin[k]" class="zh" :list="'zy-' + c" style="width:92px" :disabled="readOnly">
              <datalist :id="'zy-' + c"><option v-for="o in options[c] || []" :key="o" :value="o" /></datalist>
            </label>
          </div>
          <label class="grow">Meaning <input v-model="w.meaning" maxlength="200" :disabled="readOnly"></label>
          <button v-if="!readOnly" class="pill small danger" @click="item.words.splice(j, 1)">✕</button>
          <span v-if="w.uncertain" class="badge" :title="w.note">⚠ {{ w.note || 'check' }}</span>
        </div>
        <button v-if="!readOnly && item.words.length < 6" class="pill small" @click="item.words.push(blankWord())">+ word</button>
      </div>

      <div v-if="!readOnly" class="row">
        <button class="pill" @click="s.items.push(blankItem())">+ Character</button>
        <button class="pill primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save set' }}</button>
        <span v-if="msg" class="badge ok">{{ msg }}</span>
        <span v-if="error" class="error">{{ error }}</span>
      </div>
      <p class="muted">Tip: on iPad, write straight into any box with the Apple Pencil (Scribble). Zhuyin is suggested automatically. Check polyphonic characters such as 著, 更, 子.</p>
    </template>
  </div>
</template>

<style scoped>
.meta { margin-bottom: 14px; align-items: end }
.grow { flex: 1; min-width: 180px }
.check { flex-direction: row !important; align-items: center; gap: 8px; color: var(--ink) !important }
.item { margin-bottom: 12px; display: flex; flex-direction: column; gap: 10px }
.item.uncertain, .word.uncertain { box-shadow: inset 4px 0 0 var(--star) }
.char { width: 72px; font-size: 32px; text-align: center }
.wordin { width: 150px; font-size: 24px }
.word { padding-left: 24px; align-items: end }
.zys { display: flex; gap: 6px; flex-wrap: wrap }
.tools { margin-left: auto }
.warn { border-left: 6px solid var(--star); margin-bottom: 14px }
</style>
