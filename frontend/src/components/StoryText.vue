<script setup>
// 課文 text laid out like the textbook: vertical columns read right to left, zhuyin to the right of
// each character, 生字 words highlighted. Also renders horizontally (for sentence cards) and with
// blanks (填空). Text is rendered as text nodes only, never as HTML.
import { computed } from 'vue'
import Zhuyin from './Zhuyin.vue'
import { isHanzi, numeral, verticalGlyph } from '../lib/reading.js'

const props = defineProps({
  paras: { type: Array, required: true }, // [{ n, text, zhuyin: [...], marks?: [...] }]
  vertical: { type: Boolean, default: true },
  showZhuyin: { type: Boolean, default: true },
  size: { type: Number, default: 34 },
  blanks: { type: Object, default: () => ({}) }, // `${n}:${i}` → 'todo' | 'now' | 'done'
  active: { type: Number, default: null }, // paragraph being read aloud
  numbered: { type: Boolean, default: false },
})
const emit = defineEmits(['tapChar', 'tapLabel'])

const OPENING = '「『（《'

// Group each character with the punctuation around it so a column never starts with 「，」 or ends with 「「」.
function groups(p) {
  const out = []
  let open = []
  ;[...p.text].forEach((c, i) => {
    const cell = { i, c, zy: p.zhuyin?.[i] || '', mark: p.marks?.[i] || '', blank: props.blanks[`${p.n}:${i}`] || '' }
    if (OPENING.includes(c)) open.push(cell)
    else if (isHanzi(c) || !out.length) { out.push([...open, cell]); open = [] } else out[out.length - 1].push(cell)
  })
  if (open.length) out.push(open)
  return out
}
const laid = computed(() => props.paras.map((p) => ({ ...p, groups: groups(p) })))
const zySize = computed(() => Math.max(10, Math.round(props.size * 0.36)))
const glyph = (c) => (props.vertical ? verticalGlyph(c) : c)
</script>

<template>
  <div class="story zh" :class="{ vertical, nozy: !showZhuyin }" :style="{ '--fs': size + 'px' }">
    <p v-for="p in laid" :key="p.n" class="para" :class="{ active: active === p.n }">
      <button v-if="numbered" class="num" :aria-label="`第${numeral(p.n)}段`" @click="emit('tapLabel', p.n)">{{ numeral(p.n) }}</button>
      <span v-for="(g, gi) in p.groups" :key="gi" class="grp"><span
          v-for="cell in g" :key="cell.i" class="cell" :class="[cell.mark, cell.blank && 'blank ' + cell.blank, { zyon: cell.zy && (showZhuyin || cell.blank) }]"
          @click="emit('tapChar', { n: p.n, i: cell.i, c: cell.c })"><span class="ch">{{ glyph(cell.c) }}</span><Zhuyin
          v-if="cell.zy && (showZhuyin || cell.blank)" :syl="cell.zy" :size="zySize" class="zy" /></span></span>
    </p>
  </div>
</template>

<style scoped>
.story { font-size: var(--fs); line-height: 1 }
/* width: 100% matters: otherwise the vertical box grows to the whole text and the page clips it
   on the wrong side (the story must start at the right, with paragraph 一). */
.story.vertical { writing-mode: vertical-rl; width: 100%; height: 100%; overflow-x: auto; overflow-y: hidden; -webkit-overflow-scrolling: touch }
.para { margin: 0; margin-block-end: .7em; padding: .25em; border-radius: 12px; transition: background .2s }
.para.active { background: rgba(255, 154, 31, .18) }
.num { display: inline-flex; align-items: center; justify-content: center; writing-mode: horizontal-tb; width: 1.25em; height: 1.25em; font-size: .55em; margin-inline-end: 1.1em; vertical-align: middle; border: 2px solid var(--word); color: var(--word); border-radius: 6px; background: var(--card) }
.grp { display: inline-block; white-space: nowrap }
.cell { display: inline-flex; align-items: center; writing-mode: horizontal-tb; height: 1.3em; margin: 0 .12em; vertical-align: top }
.story:not(.vertical):not(.nozy) .cell { height: 1.6em }
.vertical .cell { height: 1.2em; margin: .05em .18em }
.ch { display: inline-block; width: 1em; text-align: center }
.zy { width: .5em; margin-left: .04em; font-weight: 400 !important }
.story:not(.nozy) .cell:not(.zyon) { padding-right: .54em } /* punctuation keeps the column width */
.word .ch { color: var(--word) }
.main .ch { color: var(--word); font-weight: 700 }
/* Blanks keep their size; the character is transparent until written. */
.blank .ch { color: transparent; border-radius: 6px }
.blank.todo .ch { box-shadow: inset 0 0 0 2px var(--soft); background: var(--paper) }
.blank.now .ch { box-shadow: inset 0 0 0 3px var(--stroke); background: var(--paper); animation: glow 1.2s ease-in-out infinite alternate }
.blank.done .ch { color: var(--green); font-weight: 700 }
.blank .zy { color: var(--stroke) }
@keyframes glow { from { box-shadow: inset 0 0 0 3px var(--stroke) } to { box-shadow: inset 0 0 0 3px var(--star), 0 0 0 5px rgba(255, 154, 31, .35) } }
</style>
