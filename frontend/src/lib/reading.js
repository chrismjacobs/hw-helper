// Helpers for the 課文 (lesson text) screens: highlighting, sentence splitting, scoring, read-aloud.

export const isHanzi = (c) => /[㐀-鿿豈-﫿]/.test(c)

// Attempt targets (see app/api/student.py): one paragraph, or the whole story.
export const paraTarget = (setId, n) => ({ type: 'para', id: setId * 100 + n })
export const storyTarget = (setId) => ({ type: 'story', id: setId })
export const keyOf = (t) => `${t.type}:${t.id}`

export const NUMERALS = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十']
export const numeral = (n) => (n < 10 ? NUMERALS[n] : String(n + 1))

// Vertical presentation forms, so punctuation sits top-right in vertical text as in the textbook.
const VERTICAL = { '，': '︐', '。': '︒', '！': '︕', '？': '︖', '：': '︓', '；': '︔', '、': '︑', '「': '﹁', '」': '﹂', '『': '﹃', '』': '﹄', '（': '︵', '）': '︶', '…': '︙', '—': '︱' }
export const verticalGlyph = (c) => VERTICAL[c] || c

// Per character of `text`: 'main' (a 生字 of the set), 'word' (inside one of the set's words), or ''.
export function marksFor(text, items) {
  const chars = [...text]
  const out = chars.map(() => '')
  const words = [...new Set(items.flatMap((it) => it.words.map((w) => w.word)))].sort((a, b) => b.length - a.length)
  for (const w of words) {
    let at = text.indexOf(w)
    while (at >= 0) {
      for (let k = 0; k < [...w].length; k++) if (!out[at + k]) out[at + k] = 'word'
      at = text.indexOf(w, at + 1)
    }
  }
  const mains = new Set(items.map((it) => it.char))
  chars.forEach((c, i) => { if (mains.has(c)) out[i] = 'main' })
  return out
}

// Split a paragraph into clauses for 排句子: break after ，。！？：；, keep a closing quote with its
// clause, and join very short clauses (≤ 3 characters, e.g. 「夏天，」) to the next one.
const BREAK = '，。！？：；'
export function clauses(text, zhuyin = []) {
  const chars = [...text]
  const raw = []
  let cur = []
  chars.forEach((c, i) => {
    cur.push(i)
    const next = chars[i + 1]
    if (BREAK.includes(c) && !(next && '」』'.includes(next))) { raw.push(cur); cur = [] }
    else if ('」』'.includes(c) && i > 0 && BREAK.includes(chars[i - 1])) { raw.push(cur); cur = [] }
  })
  if (cur.length) raw.push(cur)
  const merged = []
  let carry = []
  raw.forEach((idx, r) => {
    const all = [...carry, ...idx]
    carry = []
    const short = all.filter((i) => isHanzi(chars[i])).length <= 3
    if (short && r < raw.length - 1) carry = all // join to the next clause
    else if (short && merged.length) merged[merged.length - 1].push(...all) // short last clause: join back
    else merged.push(all)
  })
  return merged.map((idx, k) => ({
    k, start: idx[0], text: idx.map((i) => chars[i]).join(''), zhuyin: idx.map((i) => zhuyin[i] || ''),
  }))
}

// Shuffle that never returns the original order (for 2+ pieces).
export function shuffled(list) {
  if (list.length < 2) return [...list]
  for (;;) {
    const a = [...list]
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      ;[a[i], a[j]] = [a[j], a[i]]
    }
    if (a.some((x, i) => x !== list[i])) return a
  }
}

// Stars for putting n pieces in order: no wrong taps → 3, up to a third of n → 2, otherwise 1.
export function orderStars(mistakes, n) {
  if (mistakes === 0) return 3
  if (mistakes <= Math.max(1, Math.ceil(n / 3))) return 2
  return 1
}

// Read-aloud with the iPad's built-in voice (works offline once iOS has the voice). Prefers a
// Taiwanese Mandarin voice.
export const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window
let voice = null
function pickVoice() {
  const vs = window.speechSynthesis.getVoices()
  voice = vs.find((v) => v.lang === 'zh-TW') || vs.find((v) => /^zh[-_](TW|Hant)/i.test(v.lang))
    || vs.find((v) => /^zh/i.test(v.lang)) || null
}
if (canSpeak) {
  pickVoice()
  window.speechSynthesis.addEventListener?.('voiceschanged', pickVoice)
}

export function speak(text, { rate = 0.8, onend } = {}) {
  if (!canSpeak) return
  const u = new SpeechSynthesisUtterance(text)
  u.lang = voice?.lang || 'zh-TW'
  if (voice) u.voice = voice
  u.rate = rate
  u.onend = () => onend?.()
  u.onerror = () => onend?.()
  window.speechSynthesis.speak(u)
}

export function stopSpeaking() {
  if (canSpeak) window.speechSynthesis.cancel()
}
