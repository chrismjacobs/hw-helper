// Choosing read-aloud voices on the iPad. iPadOS lists its robotic "Eloquence" voices (Eddy, Flo,
// Reed, Rocko, Sandy, Shelley, Grandma, Grandpa) and novelty voices (Albert, Bells, Zarvox, …)
// alongside the natural ones, and the first voice for a language is often one of them. So rank:
// premium > enhanced > standard Apple voices, never Eloquence or novelty voices. A parent can pick a
// voice and a speed on the device (parent controls); that choice is kept per device, because each
// iPad has different voices installed.

export const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window

const ROBOTIC = new Set(['Eddy', 'Flo', 'Reed', 'Rocko', 'Sandy', 'Shelley', 'Grandma', 'Grandpa',
  'Albert', 'Bad News', 'Bahh', 'Bells', 'Boing', 'Bubbles', 'Cellos', 'Good News', 'Jester', 'Organ',
  'Superstar', 'Trinoids', 'Whisper', 'Wobble', 'Zarvox', 'Fred', 'Junior', 'Kathy', 'Ralph'])
// Natural-sounding standard voices, used to break ties.
const GOOD = ['Serena', 'Daniel', 'Kate', 'Arthur', 'Martha', 'Stephanie', 'Oliver', 'Jamie', 'Samantha',
  'Ava', 'Allison', 'Susan', 'Tom', 'Zoe', 'Evan', 'Nathan', 'Joelle', 'Noelle', 'Karen', 'Moira', 'Tessa',
  'Meijia', 'Mei-Jia', 'Tingting', 'Kyoko', 'Otoya', 'Hattori', 'O-ren']

let voices = []
const listeners = new Set()
function load() {
  voices = window.speechSynthesis.getVoices()
  listeners.forEach((f) => f(voices))
}
if (canSpeak) {
  load()
  window.speechSynthesis.addEventListener?.('voiceschanged', load)
}
export function onVoices(f) { listeners.add(f); f(voices); return () => listeners.delete(f) }

const baseName = (v) => v.name.replace(/\s*\(.*\)\s*$/, '').trim()
export const isRobotic = (v) => /eloquence|speech\.synthesis\.voice\./i.test(v.voiceURI || '') || ROBOTIC.has(baseName(v))
const quality = (v) => (/premium/i.test(v.voiceURI + v.name) ? 3 : /enhanced/i.test(v.voiceURI + v.name) ? 2 : 1)
export const qualityLabel = (v) => ['', '', 'Enhanced', 'Premium'][quality(v)]
const norm = (l) => (l || '').replace('_', '-').toLowerCase()

// Voices for a language family ('en', 'zh' or 'ja'), best first; `lang` (e.g. en-GB, zh-TW) ranks higher.
// Chinese: Cantonese (zh-HK) is left out, and a Taiwan voice beats a better-quality mainland one.
export function voicesFor(family, lang) {
  return voices
    .filter((v) => norm(v.lang).startsWith(family) && !isRobotic(v) && !(family === 'zh' && /hk|yue/.test(norm(v.lang))))
    .map((v) => {
      const g = GOOD.indexOf(baseName(v))
      // The accent the parent chose beats voice quality (an American voice when en-US is set).
      const langBonus = norm(v.lang) === norm(lang) ? (family === 'en' ? 250 : 500) : 0
      return { v, score: quality(v) * 100 + langBonus + (g >= 0 ? 20 - g / 10 : 0) + (v.localService ? 1 : 0) }
    })
    .sort((a, b) => b.score - a.score)
    .map((x) => x.v)
}

// Device choice: { voice: voiceURI, rate } per language family.
const KEY = (family) => `voice:${family}`
export function deviceVoice(family) {
  try { return JSON.parse(localStorage.getItem(KEY(family)) || '{}') } catch { return {} }
}
export function setDeviceVoice(family, choice) { localStorage.setItem(KEY(family), JSON.stringify(choice)) }

export const SPEEDS = { slow: 0.8, normal: 0.95 }

function pick(family, lang) {
  const chosen = deviceVoice(family).voice
  return (chosen && voices.find((v) => v.voiceURI === chosen)) || voicesFor(family, lang)[0] || null
}

// Speak `text`. `slower` is for single words (a little slower than the chosen speed).
export function speakWith(family, text, { lang, slower = false, onend } = {}) {
  if (!canSpeak) { onend?.(); return }
  if (!voices.length) load()
  const u = new SpeechSynthesisUtterance(text)
  const v = pick(family, lang)
  if (v) u.voice = v
  u.lang = v?.lang || lang
  const base = SPEEDS[deviceVoice(family).rate] || SPEEDS.normal
  u.rate = slower ? base * 0.9 : base
  u.onend = () => onend?.()
  u.onerror = () => onend?.()
  window.speechSynthesis.speak(u)
}

export function stopSpeaking() {
  if (canSpeak) window.speechSynthesis.cancel()
}
