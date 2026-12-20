<script setup>
// Add/edit a set. Plain text inputs: on iPad, Scribble turns Apple Pencil handwriting into
// Traditional Chinese. Zhuyin is suggested automatically and always editable (polyphones!).
// Also the review screen for worksheet scans (?fromScan=<id>): nothing is saved until confirmed.
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { get, post, put } from '../../api.js'
import { session } from '../../session.js'
import AdminNav from '../../components/AdminNav.vue'
import StrokeEditor from '../../components/StrokeEditor.vue'
import { hasKanji, plainText, rubySegments } from '../../lib/japanese.js'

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

// Stroke editor in a popup, for the 生字 and every other character in its 詞語, without leaving the
// page (unsaved set edits stay). Stroke changes save on their own, not with the set.
const strokeChar = ref('')
const strokeNote = ref('')
const strokeErr = ref('')
const otherChars = (w, item) => [...new Set([...w.word].filter((c) => isHanzi(c) && c !== item.char))]
async function openStrokes(c) {
  strokeErr.value = ''
  try {
    // The editor sends the notice back when it saves, so start from the one already stored.
    const { overrides } = await get('/char-overrides')
    strokeNote.value = overrides.find((o) => o.char === c)?.note || ''
    strokeChar.value = c
  } catch (e) { strokeErr.value = `Could not open the stroke editor: ${e.message}` }
}

function blankItem() { return { char: '', zhuyin: '', meaning: '', words: [blankWord(), blankWord()] } }
function blankWord() { return { word: '', zhuyin: [], meaning: '' } }

async function suggest(text) {
  const r = await post('/zhuyin', { text })
  for (const c of r.chars) options.value[c.char] = c.options
  return r.chars.map((c) => c.zhuyin)
}

// Meaning suggestions: CC-CEDICT first, then AI (if the server has a key). Turned off for the rest of
// the page if the AI fallback reports an error, so a bad key doesn't slow every box down.
const meaningOff = ref('')

// When a character/word changes: always re-suggest zhuyin (the old one belongs to the old text), and
// fill the meaning if it is empty or still the previous suggestion. A meaning typed by hand is kept.
// `_text` / `_autoMeaning` remember what was last suggested; replies for text that has since changed
// are dropped. (These underscore fields are not sent when saving.)
async function refresh(obj, textKey, char) {
  const t = obj[textKey]
  if (obj._text === t) return
  const prevAuto = obj._autoMeaning
  obj._text = t
  const zy = await suggest(t)
  if (obj._text !== t) return
  obj.zhuyin = textKey === 'char' ? zy[0] : zy
  if (meaningOff.value || (obj.meaning && obj.meaning !== prevAuto)) return
  obj._busy = true
  try {
    const r = await post('/meaning', { text: t, char, zhuyin: zy })
    if (obj._text === t && (!obj.meaning || obj.meaning === prevAuto)) {
      obj.meaning = r.meaning || ''
      obj._autoMeaning = r.meaning || ''
    }
  } catch (e) {
    if (e.status === 503) meaningOff.value = e.message
  } finally {
    obj._busy = false
  }
}

async function onChar(item) {
  item.char = [...item.char.trim()].slice(-1).join('')
  if (isHanzi(item.char)) await refresh(item, 'char', '')
}

async function onWord(w, item) {
  w.word = w.word.trim()
  const chars = [...w.word]
  if (chars.length && chars.every(isHanzi)) await refresh(w, 'word', isHanzi(item.char) ? item.char : '')
}

// Loaded items count as already suggested for their current text, so opening a set changes nothing.
function markLoaded(set) {
  for (const i of set.items || []) {
    i._text = i.char
    for (const w of i.words || []) w._text = w.word
  }
  set.reading = set.reading || { title: '', author: '', paragraphs: [] }
  for (const p of set.reading.paragraphs) p._text = p.text
  return set
}

// --- 課文 (lesson text) ---------------------------------------------------------------------------
// One box per paragraph. Pasting text with line breaks splits it into paragraphs. Zhuyin is
// suggested per paragraph; when a paragraph is edited, zhuyin already checked for the unchanged
// start and end of the text is kept, and only the changed middle is re-suggested.
function blankPara() { return { text: '', zhuyin: [] } }

async function onPara(n) {
  const list = s.value.reading.paragraphs
  const parts = list[n].text.split(/\n+/).map((t) => t.replace(/\s+/g, '')).filter(Boolean)
  if (parts.length > 1) {
    list.splice(n, 1, ...parts.map((t) => ({ text: t, zhuyin: [] })))
    for (let k = n; k < n + parts.length; k++) await suggestPara(list[k])
    return
  }
  list[n].text = parts[0] || ''
  await suggestPara(list[n])
}

async function suggestPara(p) {
  const t = p.text
  if (p._text === t) return
  const oldChars = [...(p._text || '')]
  const oldZy = p.zhuyin || []
  p._text = t
  if (!t) { p.zhuyin = []; return }
  const zy = await suggest(t)
  if (p._text !== t) return
  const chars = [...t]
  let a = 0
  while (a < chars.length && a < oldChars.length && chars[a] === oldChars[a]) a++
  let b = 0
  while (b < chars.length - a && b < oldChars.length - a && chars[chars.length - 1 - b] === oldChars[oldChars.length - 1 - b]) b++
  p.zhuyin = chars.map((_, i) => (i < a ? oldZy[i] : i >= chars.length - b ? oldZy[oldChars.length - (chars.length - i)] : zy[i]) ?? zy[i] ?? '')
}

// Opening the zhuyin check loads the reading options for each character (to flag polyphones).
async function loadOptions(p, e) {
  if (e.target.open && p.text && !p._opts) { p._opts = true; await suggest(p.text) }
}
// pypinyin lists rare extra readings for most characters, so ⚠ is limited to common 破音字 in
// primary-school texts (plus 一 and 不, whose tone changes in context).
const POLYPHONES = new Set([...'一不了的得地著和都便長樂行重還為種教看要好少分相差當朝藏覺數假應空背調傳強發中只會更那哪個麼子們說興正參乾倒處乘曾單量轉夫露薄血削給呢吧啊兒頭裡上下來過起去面'])
const isPoly = (c) => c === '一' || c === '不' || (POLYPHONES.has(c) && (options.value[c] || []).length > 1)
const readingChars = computed(() => [...new Set((s.value?.reading?.paragraphs || []).flatMap((p) => [...p.text]).filter(isHanzi))])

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

// --- English sets: spelling words (with a Chinese meaning) and a story without zhuyin ---------------
const isEn = computed(() => s.value?.lang === 'en')
const isJa = computed(() => s.value?.lang === 'ja')
const isZh = computed(() => !isEn.value && !isJa.value)
const LANG_NAME = { en: 'English set', ja: '日本語 set' }

// --- Japanese sets: kanji / kana words with a kana reading, story with 漢字{よみ} furigana ----------
// Same rules as the server: every {reading} straight after kanji, and in kana.
function rubyProblem(t) {
  if (!t) return ''
  if (/[{}]/.test(plainText(t))) return 'Write furigana in braces straight after the kanji, like 王{おう}さま.'
  const bad = rubySegments(t).find((g) => g.rt !== undefined && !/^[ぁ-ゖゝゞァ-ヺー-ヿ]+$/.test(g.rt))
  return bad ? `The reading of ${bad.t} must be kana.` : ''
}
function inJaStory(w) { return (s.value?.reading?.paragraphs || []).some((p) => plainText(p.text).includes(w)) }
function onJaPara(n) {
  const list = s.value.reading.paragraphs
  const parts = list[n].text.split(/\n+/).map((t) => t.trim()).filter(Boolean)
  if (parts.length > 1) list.splice(n, 1, ...parts.map((t) => ({ text: t })))
}
const bulk = ref('')
function addBulk() {
  const words = bulk.value.split(/[\s,;、，]+/).map((w) => w.trim()).filter(Boolean)
  const have = new Set(s.value.items.map((i) => i.char.toLowerCase()))
  for (const w of words) if (!have.has(w.toLowerCase())) { s.value.items.push({ char: w, zhuyin: '', meaning: '', words: [] }); have.add(w.toLowerCase()) }
  s.value.items = s.value.items.filter((i) => i.char || i.meaning)
  bulk.value = ''
}
function onEnPara(n) {
  const list = s.value.reading.paragraphs
  const parts = list[n].text.split(/\n\s*\n|\n/).map((t) => t.replace(/\s+/g, ' ').trim()).filter(Boolean)
  if (parts.length > 1) list.splice(n, 1, ...parts.map((t) => ({ text: t })))
}
// Spelling words that never appear in the story (simple forms such as steps / stepped count).
const SUFFIXES = ['', 's', 'es', 'ed', 'd', 'ing', 'er', 'est']
const storyWords = computed(() => new Set((s.value?.reading?.paragraphs || []).flatMap((p) => p.text.toLowerCase().match(/[a-z]+(?:'[a-z]+)*/g) || [])))
function inStory(w) {
  w = w.toLowerCase()
  return [...storyWords.value].some((t) => t.startsWith(w) && (SUFFIXES.includes(t.slice(w.length)) || (t[w.length] === w.at(-1) && SUFFIXES.includes(t.slice(w.length + 1)))))
}

async function save() {
  error.value = ''
  saving.value = true
  const rd = s.value.reading
  const paras = rd.paragraphs.filter((p) => p.text).map((p) => (isZh.value ? { text: p.text, zhuyin: [...p.zhuyin] } : { text: p.text }))
  const payload = {
    title: s.value.title, unit: s.value.unit === '' || s.value.unit == null ? null : +s.value.unit, shared: !!s.value.shared,
    reading: paras.length ? { title: rd.title, author: rd.author, paragraphs: paras } : null,
    items: s.value.items.filter((i) => i.char).map((i) => ({
      id: i.id, char: i.char.trim(), zhuyin: i.zhuyin, meaning: i.meaning,
      words: (i.words || []).filter((w) => w.word).map((w) => ({ id: w.id, word: w.word, zhuyin: w.zhuyin, meaning: w.meaning })),
    })),
  }
  if (!props.id) payload.lang = s.value.lang || 'zh'
  try {
    const r = props.id ? await put(`/sets/${props.id}`, payload) : await post('/sets', payload)
    msg.value = 'Saved ✓'
    s.value = markLoaded(r.set) // carries the new item/word ids, so later saves update in place
    if (!props.id) router.replace(`/admin/sets/${r.set.id}`)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  if (props.id) {
    s.value = markLoaded((await get(`/sets/${props.id}`)).set)
  } else if (route.query.fromScan) {
    const scan = (await get(`/scans/${route.query.fromScan}`)).scan
    s.value = markLoaded(fromScan(scan.extracted || {}))
  } else if (route.query.lang === 'en' || route.query.lang === 'ja') {
    s.value = { lang: route.query.lang, title: '', unit: null, shared: false, items: [], reading: { title: '', author: '', paragraphs: [{ text: '' }] } }
  } else {
    s.value = { lang: 'zh', title: '', unit: null, shared: false, items: [blankItem()], reading: { title: '', author: '', paragraphs: [] } }
  }
})
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>{{ props.id ? `Edit ${LANG_NAME[s?.lang] || 'set'}` : route.query.fromScan ? 'Review scanned worksheet' : `New ${LANG_NAME[s?.lang] || 'set'}` }}</h1>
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

      <template v-if="isZh">
      <div v-for="(item, i) in s.items" :key="item.id || 'n' + i" class="card item" :class="{ uncertain: item.uncertain }">
        <div class="row">
          <label>生字 <input v-model="item.char" class="char zh" maxlength="2" :disabled="readOnly" @change="onChar(item)"></label>
          <label>注音
            <input v-model="item.zhuyin" class="zh" :list="'zy-' + item.char" style="width:120px" :disabled="readOnly">
            <datalist :id="'zy-' + item.char"><option v-for="o in options[item.char] || []" :key="o" :value="o" /></datalist>
          </label>
          <label class="grow">Meaning <input v-model="item.meaning" maxlength="200" :disabled="readOnly" :placeholder="item._busy ? 'Looking up…' : ''"></label>
          <div v-if="!readOnly" class="row tools">
            <button class="pill small" title="Move up" @click="move(s.items, i, -1)">↑</button>
            <button class="pill small" title="Move down" @click="move(s.items, i, 1)">↓</button>
            <button class="pill small danger" @click="s.items.splice(i, 1)">✕</button>
          </div>
          <button v-if="isHanzi(item.char)" class="pill small" title="Redraw this character's strokes"
                  @click="openStrokes(item.char)">✏️ 筆順</button>
          <span v-if="item.uncertain" class="badge">⚠ check</span>
        </div>

        <div v-for="(w, j) in item.words" :key="w.id || 'w' + j" class="row word" :class="{ uncertain: w.uncertain }">
          <label>詞語 <input v-model="w.word" class="zh wordin" maxlength="8" :disabled="readOnly" @change="onWord(w, item)"></label>
          <div class="zys">
            <label v-for="(c, k) in [...w.word]" :key="k">{{ c }}
              <input v-model="w.zhuyin[k]" class="zh" :list="'zy-' + c" style="width:92px" :disabled="readOnly">
              <datalist :id="'zy-' + c"><option v-for="o in options[c] || []" :key="o" :value="o" /></datalist>
            </label>
          </div>
          <label class="grow">Meaning <input v-model="w.meaning" maxlength="200" :disabled="readOnly" :placeholder="w._busy ? 'Looking up…' : ''"></label>
          <div v-if="otherChars(w, item).length" class="row strk">
            <button v-for="c in otherChars(w, item)" :key="c" class="pill small zh"
                    :title="`Redraw the strokes of ${c}`" @click="openStrokes(c)">✏️ {{ c }}</button>
          </div>
          <button v-if="!readOnly" class="pill small danger" @click="item.words.splice(j, 1)">✕</button>
          <span v-if="w.uncertain" class="badge" :title="w.note">⚠ {{ w.note || 'check' }}</span>
        </div>
        <button v-if="!readOnly && item.words.length < 6" class="pill small" @click="item.words.push(blankWord())">+ word</button>
      </div>

      <div v-if="!readOnly" class="row">
        <button class="pill" @click="s.items.push(blankItem())">+ Character</button>
      </div>

      <div class="card reading">
        <h2>課文 Lesson text <span class="muted small">(optional)</span></h2>
        <p class="muted">For the 讀 Read, 排 Order and 填 Fill exercises. Write or paste the text, one paragraph per box
          (pasting text with line breaks splits it into paragraphs). Open "Check zhuyin" and compare with the textbook:
          ⚠ marks characters with more than one reading, and tone changes of 一 and 不 are not suggested automatically.
          Every occurrence of a 生字 becomes a blank in 填 Fill.</p>
        <div class="row">
          <label class="grow">Title 題目 <input v-model="s.reading.title" class="zh" maxlength="60" :disabled="readOnly"></label>
          <label class="grow">Author 作者 <input v-model="s.reading.author" class="zh" maxlength="60" :disabled="readOnly"></label>
        </div>
        <div v-for="(p, n) in s.reading.paragraphs" :key="n" class="para">
          <div class="row top">
            <b class="zh">第{{ n + 1 }}段</b>
            <textarea v-model="p.text" class="zh" rows="3" maxlength="2000" :disabled="readOnly" @change="onPara(n)"></textarea>
            <div v-if="!readOnly" class="row tools">
              <button class="pill small" title="Move up" @click="move(s.reading.paragraphs, n, -1)">↑</button>
              <button class="pill small" title="Move down" @click="move(s.reading.paragraphs, n, 1)">↓</button>
              <button class="pill small danger" @click="s.reading.paragraphs.splice(n, 1)">✕</button>
            </div>
          </div>
          <details v-if="p.text" @toggle="loadOptions(p, $event)">
            <summary>Check zhuyin 注音</summary>
            <div class="zygrid">
              <template v-for="(c, i) in [...p.text]">
                <label v-if="isHanzi(c)" :key="i" :class="{ poly: isPoly(c) }"><span class="zh">{{ c }}{{ isPoly(c) ? ' ⚠' : '' }}</span>
                  <input v-model="p.zhuyin[i]" class="zh" :list="'rzy-' + c" :disabled="readOnly">
                </label>
              </template>
            </div>
          </details>
        </div>
        <datalist v-for="c in readingChars" :id="'rzy-' + c" :key="c"><option v-for="o in options[c] || []" :key="o" :value="o" /></datalist>
        <button v-if="!readOnly" class="pill small" @click="s.reading.paragraphs.push(blankPara())">+ Paragraph 段落</button>
      </div>

      </template>

      <template v-else-if="isEn">
        <div class="card en">
          <h2>Spelling words <span class="muted small">(English set)</span></h2>
          <p class="muted">One English word each. The meaning is shown in Chinese while spelling (optional).
            Words marked "not in story" won't become blanks in the story's Fill exercise.</p>
          <div v-for="(item, i) in s.items" :key="item.id || 'n' + i" class="row enword">
            <span class="muted">{{ i + 1 }}</span>
            <label>Word <input v-model="item.char" class="wordin" maxlength="32" autocapitalize="off" autocorrect="off" spellcheck="false" :disabled="readOnly"></label>
            <label class="grow">中文 Meaning <input v-model="item.meaning" class="zh" maxlength="200" :disabled="readOnly"></label>
            <span v-if="item.char && s.reading.paragraphs.some((p) => p.text) && !inStory(item.char)" class="badge">not in story</span>
            <div v-if="!readOnly" class="row tools">
              <button class="pill small" title="Move up" @click="move(s.items, i, -1)">↑</button>
              <button class="pill small" title="Move down" @click="move(s.items, i, 1)">↓</button>
              <button class="pill small danger" @click="s.items.splice(i, 1)">✕</button>
            </div>
          </div>
          <div v-if="!readOnly" class="row">
            <button class="pill small" @click="s.items.push({ char: '', zhuyin: '', meaning: '', words: [] })">+ Word</button>
            <input v-model="bulk" class="grow" placeholder="Or type several words: hot, cool, warm" autocapitalize="off" autocorrect="off" spellcheck="false" @keydown.enter="addBulk">
            <button class="pill small" :disabled="!bulk.trim()" @click="addBulk">Add words</button>
          </div>
        </div>

        <div class="card reading">
          <h2>Story <span class="muted small">(optional)</span></h2>
          <p class="muted">For the Read, Order and Fill exercises. One paragraph per box (pasting text with line breaks
            splits it). Sentences end at . ! or ? for Order. Every spelling word in the story (also forms like
            steps / stepped) becomes a blank in Fill.</p>
          <div class="row">
            <label class="grow">Title <input v-model="s.reading.title" maxlength="60" :disabled="readOnly"></label>
            <label class="grow">Author / source <input v-model="s.reading.author" maxlength="60" :disabled="readOnly"></label>
          </div>
          <div v-for="(p, n) in s.reading.paragraphs" :key="n" class="para">
            <div class="row top">
              <b>{{ n + 1 }}</b>
              <textarea v-model="p.text" rows="3" maxlength="2000" :disabled="readOnly" @change="onEnPara(n)"></textarea>
              <div v-if="!readOnly" class="row tools">
                <button class="pill small" title="Move up" @click="move(s.reading.paragraphs, n, -1)">↑</button>
                <button class="pill small" title="Move down" @click="move(s.reading.paragraphs, n, 1)">↓</button>
                <button class="pill small danger" @click="s.reading.paragraphs.splice(n, 1)">✕</button>
              </div>
            </div>
          </div>
          <button v-if="!readOnly" class="pill small" @click="s.reading.paragraphs.push({ text: '' })">+ Paragraph</button>
        </div>
      </template>

      <template v-else>
        <div class="card en" lang="ja">
          <h2>Words to write <span class="muted small">(日本語 set)</span></h2>
          <p class="muted">One kanji (王), kanji word (馬車) or kana word (はだし) each. Kanji need their reading in kana;
            kana words need none. The meaning (Chinese or English) is shown while writing. Kanji the child already
            writes in Chinese are marked 你會寫 automatically; ones Japan writes in a different stroke order get a notice.</p>
          <div v-for="(item, i) in s.items" :key="item.id || 'n' + i" class="row enword">
            <span class="muted">{{ i + 1 }}</span>
            <label>Word 字 <input v-model="item.char" class="wordin jp" maxlength="12" autocapitalize="off" autocorrect="off" spellcheck="false" :disabled="readOnly"></label>
            <label>Reading よみ <input v-model="item.zhuyin" class="jp" style="width:140px" maxlength="32" :placeholder="hasKanji(item.char) ? 'おう' : '—'" :disabled="readOnly || !hasKanji(item.char)"></label>
            <label class="grow">Meaning 意思 <input v-model="item.meaning" class="zh" maxlength="200" :disabled="readOnly"></label>
            <span v-if="item.char && s.reading.paragraphs.some((p) => p.text) && !inJaStory(item.char)" class="badge">not in story</span>
            <div v-if="!readOnly" class="row tools">
              <button class="pill small" title="Move up" @click="move(s.items, i, -1)">↑</button>
              <button class="pill small" title="Move down" @click="move(s.items, i, 1)">↓</button>
              <button class="pill small danger" @click="s.items.splice(i, 1)">✕</button>
            </div>
          </div>
          <div v-if="!readOnly" class="row">
            <button class="pill small" @click="s.items.push({ char: '', zhuyin: '', meaning: '', words: [] })">+ Word</button>
          </div>
        </div>

        <div class="card reading" lang="ja">
          <h2>おはなし Story <span class="muted small">(optional)</span></h2>
          <p class="muted">One paragraph per box (pasting text with line breaks splits it). Add furigana in braces straight after
            the kanji: <b class="jp">王{おう}さま</b>, <b class="jp">馬車{ばしゃ}</b>. Spaces between phrases are kept, as in
            books for young readers. Read-aloud uses the furigana, so the iPad voice doesn't misread kanji.</p>
          <div class="row">
            <label class="grow">Title 題名 <input v-model="s.reading.title" class="jp" maxlength="120" :disabled="readOnly"></label>
            <label class="grow">Author / source <input v-model="s.reading.author" maxlength="60" :disabled="readOnly"></label>
          </div>
          <div v-for="(p, n) in s.reading.paragraphs" :key="n" class="para">
            <div class="row top">
              <b>{{ n + 1 }}</b>
              <textarea v-model="p.text" class="jp" rows="3" maxlength="600" :disabled="readOnly" @change="onJaPara(n)"></textarea>
              <div v-if="!readOnly" class="row tools">
                <button class="pill small" title="Move up" @click="move(s.reading.paragraphs, n, -1)">↑</button>
                <button class="pill small" title="Move down" @click="move(s.reading.paragraphs, n, 1)">↓</button>
                <button class="pill small danger" @click="s.reading.paragraphs.splice(n, 1)">✕</button>
              </div>
            </div>
            <p v-if="rubyProblem(p.text)" class="error">{{ rubyProblem(p.text) }}</p>
            <p v-else-if="p.text" class="preview jp"><span v-for="(g, k) in rubySegments(p.text)" :key="k"><ruby v-if="g.rt !== undefined">{{ g.t }}<rt>{{ g.rt }}</rt></ruby><template v-else>{{ g.t }}</template></span></p>
          </div>
          <button v-if="!readOnly" class="pill small" @click="s.reading.paragraphs.push({ text: '' })">+ Paragraph</button>
        </div>
      </template>

      <div v-if="!readOnly" class="row">
        <button class="pill primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save set' }}</button>
        <span v-if="msg" class="badge ok">{{ msg }}</span>
        <span v-if="error" class="error">{{ error }}</span>
      </div>
      <p v-if="isZh" class="muted">Tip: on iPad, write straight into any box with the Apple Pencil (Scribble). Zhuyin and meanings are suggested automatically. Check polyphonic characters such as 著, 更, 子.</p>
      <p v-if="meaningOff && isZh" class="muted">Meaning suggestions paused: {{ meaningOff }}</p>
      <p v-if="isZh" class="muted small">Meanings from <a href="https://cc-cedict.org/" target="_blank" rel="noopener">CC-CEDICT</a>
        (<a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a>).</p>
    </template>

    <p v-if="strokeErr" class="error">{{ strokeErr }}</p>
    <div v-if="strokeChar" class="stroke-modal" @click.self="strokeChar = ''">
      <div class="card stroke-sheet">
        <StrokeEditor :key="strokeChar" :char="strokeChar" :note="strokeNote" @close="strokeChar = ''" />
      </div>
    </div>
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
.strk { gap: 4px }
.stroke-modal { position: fixed; inset: 0; background: #0006; display: grid; place-items: center; padding: 12px; z-index: 30; overflow: auto }
.stroke-sheet { max-width: 900px; width: 100%; max-height: calc(100vh - 24px); overflow: auto }
.tools { margin-left: auto }
.warn { border-left: 6px solid var(--star); margin-bottom: 14px }
.reading { margin: 14px 0; display: flex; flex-direction: column; gap: 12px }
.reading h2 { margin: 0 }
.small { font-size: 14px }
.para { display: flex; flex-direction: column; gap: 6px; border-top: 1px solid var(--line); padding-top: 10px }
.top { align-items: flex-start }
.para textarea { flex: 1; min-width: 240px; font-size: 20px; padding: 8px; border-radius: 10px; border: 1px solid var(--line); background: var(--field); color: var(--ink) }
.en { margin-bottom: 14px; display: flex; flex-direction: column; gap: 10px }
.en h2 { margin: 0 }
.enword { align-items: end }
.enword .wordin { font-size: 20px; width: 200px }
.zygrid { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px }
.zygrid label { align-items: center; gap: 2px; padding: 2px; border-radius: 8px }
.zygrid label span { font-size: 22px; color: var(--ink) }
.zygrid label.poly { background: rgba(255, 154, 31, .25) }
.zygrid input { width: 72px; text-align: center; padding: 4px }
.jp { font-family: "Klee One", "Hiragino Mincho ProN", "Hiragino Sans", serif }
.preview { margin: 0; font-size: 22px; line-height: 2.1; background: var(--paper); border-radius: 10px; padding: 4px 10px }
.preview rt { font-size: 11px; color: var(--soft) }
</style>
