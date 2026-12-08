// Helpers for English sets: words in a story, spelling-word matching, sentences, read-aloud,
// and judging one handwritten letter (Scribble, one box per letter).

// Split text into word and non-word pieces. Hyphens split words (follow-me → follow, -, me).
const TOKEN = /[A-Za-z]+(?:['’][A-Za-z]+)*|[^A-Za-z]+/g
export function tokens(text) {
  return (text.match(TOKEN) || []).map((t) => ({ t, word: /^[A-Za-z]/.test(t) }))
}

// Is `token` the spelling word `w` or a simple form of it (steps, stepped, carpets, follows, hotter)?
// Whole words only, so "so" does not match "also" or "some".
const SUFFIXES = ['s', 'es', 'ed', 'd', 'ing', 'er', 'est']
export function isFormOf(token, w) {
  const t = token.toLowerCase().replace('’', "'")
  w = w.toLowerCase()
  if (t === w) return true
  if (!t.startsWith(w)) return false
  const rest = t.slice(w.length)
  return SUFFIXES.includes(rest) || (rest[0] === w.at(-1) && SUFFIXES.includes(rest.slice(1)))
}

// For each token: the item (spelling word) it is a form of, or null.
export function markTokens(toks, items) {
  const byLen = [...items].sort((a, b) => b.char.length - a.char.length)
  return toks.map((tk) => (tk.word ? byLen.find((it) => isFormOf(tk.t, it.char)) || null : null))
}

// Sentences of a paragraph: break after . ! ? (keeping a closing quote with its sentence).
export function sentences(text) {
  const parts = text.match(/[^.!?]+(?:[.!?]+["”’']?|$)/g) || [text]
  return parts.map((s) => s.trim()).filter(Boolean).map((s, k) => ({ k, text: s }))
}

// Read-aloud with the iPad's built-in English voice (works offline).
export const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window
let voices = []
function loadVoices() { voices = window.speechSynthesis.getVoices() }
if (canSpeak) {
  loadVoices()
  window.speechSynthesis.addEventListener?.('voiceschanged', loadVoices)
}
function pickVoice(lang) {
  return voices.find((v) => v.lang === lang) || voices.find((v) => v.lang.replace('_', '-') === lang)
    || voices.find((v) => /^en/i.test(v.lang)) || null
}

export function speakEn(text, { lang = 'en-GB', rate = 0.8, onend } = {}) {
  if (!canSpeak) return
  const u = new SpeechSynthesisUtterance(text)
  const v = pickVoice(lang)
  if (v) u.voice = v
  u.lang = v?.lang || lang
  u.rate = rate
  u.onend = () => onend?.()
  u.onerror = () => onend?.()
  window.speechSynthesis.speak(u)
}

export function stopSpeaking() {
  if (canSpeak) window.speechSynthesis.cancel()
}

// --- judging one letter ---------------------------------------------------------------------------
// Letters whose capital and small forms differ only in size: in a box of their own Scribble cannot
// tell them apart, so either case is always accepted.
const SIZE_ONLY = new Set('cosvwxzkpu')
// Shapes Scribble may return for the letter that was meant.
const LOOKALIKE = { l: 'I1|', I: 'l1|', o: '0', O: '0' }

// One written character against the expected letter → 'ok' | 'case' (right letter, wrong case,
// corrected without a slip) | 'wrong'. `caseRule` 'count' makes a wrong case a slip.
export function judgeLetter(got, want, caseRule = 'fix') {
  if (!got) return 'wrong'
  if (got === want) return 'ok'
  if (LOOKALIKE[want]?.includes(got)) return 'ok'
  if (got.toLowerCase() === want.toLowerCase()) {
    if (SIZE_ONLY.has(want.toLowerCase())) return 'ok'
    return caseRule === 'fix' ? 'case' : 'wrong'
  }
  return 'wrong'
}

// Normalise Scribble output: full-width letters → ASCII, curly apostrophe → straight, no spaces.
export const cleanInput = (s) => s.normalize('NFKC').replace(/’/g, "'").replace(/\s+/g, '')

// Stars for spelling: no slips → 3, up to a third of the letters → 2, otherwise 1.
export function spellStars(mistakes, letters) {
  if (mistakes === 0) return 3
  if (mistakes <= Math.max(1, Math.ceil(letters / 3))) return 2
  return 1
}
