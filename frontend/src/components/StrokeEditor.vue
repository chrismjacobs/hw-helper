<script setup>
// Redraw a character's strokes with the Pencil to match the Taiwan textbook: redraw, add, delete
// and reorder strokes, then preview the animation and try writing it before saving.
import { computed, onMounted, ref } from 'vue'
import { get, put } from '../api.js'
import WritingBoard from './WritingBoard.vue'
import { flipY, guessRadius, strokeFromDrawing } from '../lib/strokeDraw.js'

const props = defineProps({
  char: { type: String, required: true },
  note: { type: String, default: '' },
})
const emit = defineEmits(['saved', 'close'])

const COLORS = { stroke: '#e8770e', outline: '#d9d3c4', drawing: '#2f7d5a', paper: '#fffdf6', highlight: '#ff9a1f' }

const base = ref(null) // standard data
const draft = ref(null) // { strokes, medians }
const history = ref([])
const sel = ref(0)
const drawing = ref(null) // null | 'redraw' | 'add'
const live = ref([]) // points of the line being drawn
const radius = ref(34)
const showBase = ref(true)
const previewKey = ref(0)
const preview = ref(null)
const busy = ref(false)
const msg = ref('')
const error = ref('')
const svg = ref(null)

const n = computed(() => draft.value?.strokes.length || 0)
const changed = computed(() => history.value.length > 0)

onMounted(async () => {
  try {
    const [std, cur] = await Promise.all([
      get(`/strokes/${encodeURIComponent(props.char)}?standard=1`),
      get(`/strokes/${encodeURIComponent(props.char)}`),
    ])
    base.value = std
    draft.value = { strokes: [...cur.strokes], medians: cur.medians.map((m) => m.map((p) => [...p])) }
    radius.value = guessRadius(std)
  } catch (e) { error.value = e.message }
})

function commit(next) {
  history.value.push({ strokes: draft.value.strokes, medians: draft.value.medians })
  draft.value = next
  previewKey.value++
  msg.value = ''
}
function undo() {
  draft.value = history.value.pop()
  sel.value = Math.min(sel.value, n.value - 1)
  previewKey.value++
}

function move(d) {
  const i = sel.value
  const j = i + d
  if (j < 0 || j >= n.value) return
  const s = [...draft.value.strokes]
  const m = [...draft.value.medians];
  [s[i], s[j]] = [s[j], s[i]];
  [m[i], m[j]] = [m[j], m[i]]
  commit({ strokes: s, medians: m })
  sel.value = j
}
function remove() {
  if (n.value <= 1) return
  const i = sel.value
  commit({ strokes: draft.value.strokes.filter((_, k) => k !== i), medians: draft.value.medians.filter((_, k) => k !== i) })
  sel.value = Math.max(0, i - 1)
}

// --- drawing with the Pencil (or a finger / mouse) -------------------------------------------------
function toData(e) {
  const r = svg.value.getBoundingClientRect()
  const x = ((e.clientX - r.left) / r.width) * 1024
  const y = ((e.clientY - r.top) / r.height) * 1024
  return [x, flipY(y)]
}
function down(e) {
  if (!drawing.value) return
  try { svg.value.setPointerCapture(e.pointerId) } catch { /* pointer already gone */ }
  live.value = [toData(e)]
}
function moveP(e) {
  if (!drawing.value || !live.value.length) return
  for (const ev of e.getCoalescedEvents?.() || [e]) live.value.push(toData(ev))
}
function up() {
  if (!drawing.value || !live.value.length) return
  const made = strokeFromDrawing(live.value, radius.value)
  live.value = []
  if (!made) return
  const s = [...draft.value.strokes]
  const m = [...draft.value.medians]
  if (drawing.value === 'redraw') {
    s[sel.value] = made.stroke
    m[sel.value] = made.median
  } else {
    const at = n.value ? sel.value + 1 : 0
    s.splice(at, 0, made.stroke)
    m.splice(at, 0, made.median)
    sel.value = at
  }
  drawing.value = null
  commit({ strokes: s, medians: m })
}

const livePoints = computed(() => live.value.map(([x, y]) => `${x},${flipY(y)}`).join(' '))
const labelAt = (m) => ({ x: m[0][0], y: flipY(m[0][1]) })

// --- preview ------------------------------------------------------------------------------------------
const loader = () => Promise.resolve(draft.value)
function animate() { preview.value?.writer?.animateCharacter() }
function tryIt() {
  const w = preview.value?.writer
  if (!w) return
  w.hideCharacter()
  w.quiz({ onComplete: (d) => { msg.value = `Written with ${d.totalMistakes} slip${d.totalMistakes === 1 ? '' : 's'}.` } })
}

// --- save -----------------------------------------------------------------------------------------------
async function save() {
  busy.value = true
  error.value = ''
  try {
    const data = { strokes: draft.value.strokes, medians: draft.value.medians }
    // radStrokes (which strokes make the radical) only stays right while the strokes are unchanged.
    if (base.value?.radStrokes && n.value === base.value.strokes.length) data.radStrokes = base.value.radStrokes
    await put(`/char-overrides/${encodeURIComponent(props.char)}`, { note: props.note, data })
    history.value = []
    msg.value = 'Saved. The iPad gets it at its next sync.'
    emit('saved')
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
async function resetStandard() {
  if (!confirm(`Go back to the standard strokes for ${props.char}?`)) return
  busy.value = true
  try {
    await put(`/char-overrides/${encodeURIComponent(props.char)}`, { note: props.note, data: null })
    draft.value = { strokes: [...base.value.strokes], medians: base.value.medians.map((m) => m.map((p) => [...p])) }
    history.value = []
    previewKey.value++
    msg.value = 'Back to the standard strokes.'
    emit('saved')
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
</script>

<template>
  <div class="card editor">
    <div class="head">
      <h2 class="zh">{{ char }} <small class="muted">{{ n }} strokes{{ base && n !== base.strokes.length ? ` (standard ${base.strokes.length})` : '' }}</small></h2>
      <button class="pill small" @click="emit('close')">Close</button>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="draft" class="cols">
      <div>
        <svg ref="svg" class="pad" :class="{ drawing }" viewBox="0 0 1024 1024"
             @pointerdown.prevent="down" @pointermove.prevent="moveP" @pointerup="up" @pointercancel="up">
          <line x1="512" y1="0" x2="512" y2="1024" class="grid" />
          <line x1="0" y1="512" x2="1024" y2="512" class="grid" />
          <g transform="translate(0, 900) scale(1, -1)">
            <template v-if="showBase && base">
              <path v-for="(s, i) in base.strokes" :key="'b' + i" :d="s" class="base" />
            </template>
            <path v-for="(s, i) in draft.strokes" :key="'s' + i" :d="s" class="stroke" :class="{ sel: i === sel }"
                  @pointerdown="!drawing && (sel = i)" />
            <polyline v-for="(m, i) in draft.medians" :key="'m' + i" :points="m.map((p) => p.join(',')).join(' ')"
                      class="median" :class="{ sel: i === sel }" />
          </g>
          <g v-for="(m, i) in draft.medians" :key="'n' + i" class="num" :class="{ sel: i === sel }">
            <circle :cx="labelAt(m).x" :cy="labelAt(m).y" r="30" />
            <text :x="labelAt(m).x" :y="labelAt(m).y + 12">{{ i + 1 }}</text>
          </g>
          <polyline v-if="live.length" :points="livePoints" class="live" :style="{ strokeWidth: radius * 2 }" />
        </svg>
        <p class="hint">
          <template v-if="drawing === 'redraw'">Draw stroke {{ sel + 1 }} in one go, from where the brush starts.</template>
          <template v-else-if="drawing === 'add'">Draw the new stroke {{ sel + 2 }} in one go.</template>
          <template v-else>Tap a stroke or its number to pick it.</template>
        </p>
      </div>

      <div class="tools">
        <div class="chips">
          <button v-for="i in n" :key="i" class="chip" :class="{ on: i - 1 === sel }" @click="sel = i - 1; drawing = null">{{ i }}</button>
        </div>
        <div class="row wrap">
          <button class="pill small" :class="{ primary: drawing === 'redraw' }" @click="drawing = drawing === 'redraw' ? null : 'redraw'">✏️ Redraw {{ sel + 1 }}</button>
          <button class="pill small" :class="{ primary: drawing === 'add' }" @click="drawing = drawing === 'add' ? null : 'add'">＋ New stroke after {{ sel + 1 }}</button>
        </div>
        <div class="row wrap">
          <button class="pill small" :disabled="sel === 0" @click="move(-1)">↑ Earlier</button>
          <button class="pill small" :disabled="sel >= n - 1" @click="move(1)">↓ Later</button>
          <button class="pill small danger" :disabled="n <= 1" @click="remove">Delete {{ sel + 1 }}</button>
          <button class="pill small" :disabled="!changed" @click="undo">↶ Undo</button>
        </div>
        <label>Brush thickness {{ radius * 2 }}
          <input v-model.number="radius" type="range" min="14" max="60">
        </label>
        <label class="check"><input v-model="showBase" type="checkbox"> Show the standard shape behind</label>

        <div class="preview">
          <WritingBoard :key="previewKey" ref="preview" :char="char" :size="200" :colors="COLORS" :loader="loader" :hint="3" />
          <div class="col">
            <button class="pill small" @click="animate">▶ Animate</button>
            <button class="pill small" @click="tryIt">✍️ Try writing</button>
          </div>
        </div>

        <div class="row wrap">
          <button class="pill primary" :disabled="busy || !changed" @click="save">Save</button>
          <button class="pill small" :disabled="busy" @click="resetStandard">Standard strokes</button>
        </div>
        <p v-if="msg" class="badge ok">{{ msg }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.editor { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px }
.head { display: flex; justify-content: space-between; align-items: center }
.head h2 { margin: 0; font-size: 34px }
.head small { font-size: 15px }
.cols { display: grid; grid-template-columns: minmax(280px, 460px) minmax(260px, 1fr); gap: 18px; align-items: start }
@media (max-width: 760px) { .cols { grid-template-columns: 1fr } }
.pad { width: 100%; aspect-ratio: 1; background: #fffdf6; border: 4px solid var(--green); border-radius: 8px; touch-action: none; display: block }
.pad.drawing { border-color: var(--stroke); cursor: crosshair }
.grid { stroke: #d9d3c4; stroke-width: 3; stroke-dasharray: 18 14 }
.base { fill: #e9e4d8 }
.stroke { fill: #5b5348; opacity: .82; cursor: pointer }
.stroke.sel { fill: #e8770e; opacity: 1 }
.median { fill: none; stroke: #2f7d5a; stroke-width: 6; opacity: .5 }
.median.sel { opacity: 1; stroke-width: 9 }
.num circle { fill: #fff; stroke: #5b5348; stroke-width: 4 }
.num text { font-size: 34px; font-weight: 700; text-anchor: middle; fill: #5b5348; pointer-events: none }
.num.sel circle { stroke: #e8770e; fill: #e8770e }
.num.sel text { fill: #fff }
.num { pointer-events: none }
.live { fill: none; stroke: #2f7d5a; stroke-linecap: round; stroke-linejoin: round; opacity: .55 }
.hint { margin: 6px 0 0; color: var(--soft) }
.tools { display: flex; flex-direction: column; gap: 12px }
.chips { display: flex; flex-wrap: wrap; gap: 6px }
.chip { min-width: 44px; height: 44px; border-radius: 10px; background: var(--field); box-shadow: 0 2px 0 var(--line); font-weight: 700 }
.chip.on { background: var(--stroke); color: #fff }
.row.wrap { flex-wrap: wrap }
.check { display: flex; flex-direction: row; gap: 8px; align-items: center }
.check input { width: 22px; height: 22px; margin: 0 }
.preview { display: flex; gap: 12px; align-items: center }
.col { display: flex; flex-direction: column; gap: 8px }
</style>
