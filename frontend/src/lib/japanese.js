// Japanese sets: furigana markup, read-aloud and the 読 reading quiz.
// Story text carries furigana as 漢字{よみ}: the braces belong to the run of kanji just before them.
import { speakWith } from './voices.js'

const KANJI = '\\u4e00-\\u9fff\\u3400-\\u4dbf\\uf900-\\ufaff々〆ヶ'
const RUBY = new RegExp(`([${KANJI}]+)\\{([^{}]*)\\}`, 'g')
export const hasKanji = (s) => new RegExp(`[${KANJI}]`).test(s || '')

// "王{おう}さまが" → [{ t: '王', rt: 'おう' }, { t: 'さまが' }]
export function rubySegments(text) {
  const out = []
  let last = 0
  for (const m of (text || '').matchAll(RUBY)) {
    if (m.index > last) out.push({ t: text.slice(last, m.index) })
    out.push({ t: m[1], rt: m[2] })
    last = m.index + m[0].length
  }
  if (last < (text || '').length) out.push({ t: text.slice(last) })
  return out
}

// Kanji version (for display) or kana version (for read-aloud: the iPad voice misreads kanji).
export const plainText = (text) => (text || '').replace(RUBY, '$1')
export const kanaText = (text) => (text || '').replace(RUBY, '$2')

// Split plain segments so the set's words (はだし, 王, 馬車…) can be shown in colour and tapped.
export function markSegments(text, items) {
  const words = [...new Set(items.map((it) => it.char))].sort((a, b) => b.length - a.length)
  const out = []
  // Plain kana between words: split at spaces and punctuation so each phrase can be tapped.
  const plain = (t) => { for (const m of t.matchAll(/[^\s、。「」！？]+|[\s、。「」！？]+/g)) out.push({ t: m[0] }) }
  for (const seg of rubySegments(text)) {
    if (seg.rt !== undefined) {
      const it = items.find((x) => seg.t.includes(x.char) && hasKanji(x.char))
      out.push({ ...seg, item: it || null })
      continue
    }
    let rest = seg.t
    while (rest) {
      let best = null
      for (const w of words) {
        if (hasKanji(w)) continue // kanji words carry furigana, handled above
        const i = rest.indexOf(w)
        if (i >= 0 && (!best || i < best.i)) best = { i, w }
      }
      if (!best) { plain(rest); break }
      if (best.i) plain(rest.slice(0, best.i))
      out.push({ t: best.w, item: items.find((x) => x.char === best.w) })
      rest = rest.slice(best.i + best.w.length)
    }
  }
  return out
}

// What tapping segment i says. A particle on its own sounds wrong (は is "wa" only as a particle,
// へ is "e") and means little, so it is said with the word before it: みちは, not は.
const PARTICLES = new Set(['は', 'へ', 'を', 'が', 'の', 'に', 'と', 'も', 'で', 'や', 'か', 'ね', 'よ', 'から', 'まで', 'より'])
export function spokenAt(segs, i) {
  const s = segs[i]
  const prev = segs[i - 1]
  if (!PARTICLES.has(s.t) || !prev || !/[\p{L}\p{N}]/u.test(prev.t)) return s.rt || s.t
  return (prev.rt || prev.t) + s.t
}

export function speakJa(text, { onend, slower = false } = {}) {
  speakWith('ja', text, { lang: 'ja-JP', onend, slower })
}

const FILLER = ['やま', 'かわ', 'そら', 'はな', 'みず', 'ほし', 'くち', 'め', 'て', 'き']

// Three choices for the 読 quiz: the right reading, plus other readings from the set (then fillers).
export function readingChoices(item, items) {
  const others = [...new Set(items.map((x) => x.zhuyin).filter((r) => r && r !== item.zhuyin))]
  const pool = shuffle(others).concat(shuffle(FILLER.filter((r) => r !== item.zhuyin && !others.includes(r))))
  return shuffle([item.zhuyin, ...pool.slice(0, 2)])
}

export function shuffle(a) {
  const b = [...a]
  for (let i = b.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[b[i], b[j]] = [b[j], b[i]]
  }
  return b
}

// What a kanji means for a child who already writes Traditional Chinese (from the stroke data).
export const TW = {
  same: { label: '你會寫 ✓', long: '和中文一樣 Same as Chinese', cls: 'ok' },
  order: { label: '筆順不同', long: '筆順不同 Japan writes the strokes in a different order. Watch first!', cls: 'warn' },
  count: { label: '筆畫不同', long: '筆畫不同 A part has a different number of strokes in Japan.', cls: 'warn' },
  shape: { label: '字形略不同', long: '字形略不同 The Japanese shape is a little different.', cls: 'warn' },
  new: { label: '日本字', long: '日本的寫法 The Japanese way of writing it (e.g. 国 for 國).', cls: '' },
}
