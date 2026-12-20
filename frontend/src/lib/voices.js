// Choosing read-aloud voices on the iPad. iPadOS lists its robotic "Eloquence" voices (Eddy, Flo,
// Reed, Rocko, Sandy, Shelley, Grandma, Grandpa) and novelty voices (Albert, Bells, Zarvox, …)
// alongside the natural ones, and the first voice for a language is often one of them. So rank:
// premium > enhanced > standard Apple voices, never Eloquence or novelty voices. A parent can pick a
// voice and a speed on the device (parent controls); that choice is kept per device, because each
// iPad has different voices installed.

import { audioCtx, whenRunning } from './audioctx.js'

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

// --- Recorded clips (ElevenLabs, made with `flask audio`) -------------------------------------------
// Each set in the bundle carries audio: { clipKey: clip id }. A text with a clip plays the MP3 (cached
// for offline by lib/offline.js); anything else, or a clip that fails to play, uses the iPad voice.

// Lookup key for a spoken text, tidied. English single words are lower-case, so "The" at the start
// of a sentence and "the" share one clip. (Same rule as clip_key in app/audio.py.)
export function clipKey(lang, text) {
  let t = (text || '').normalize('NFC').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim()
  if (lang === 'en' && !t.includes(' ')) t = t.toLowerCase()
  return t
}

let clips = {} // family → { key: id }
export function setClips(sets) {
  clips = {}
  for (const s of sets || []) Object.assign((clips[s.lang || 'zh'] ||= {}), s.audio || {})
}
export const clipUrl = (id) => `/api/audio/${id}.mp3`
export function clipFor(family, text) {
  const id = clips[family]?.[clipKey(family, text)]
  return id ? clipUrl(id) : null
}

const CLIP_SPEEDS = { slow: 0.85, normal: 1 }
let player = null // one <audio>, reused: iOS lets it play again once a tap has started it
let endClip = null // finishes the clip now playing (calls its onend)

function playClip(url, rate, onend, fallback) {
  player ||= new Audio()
  const p = player
  let done = false
  const finish = (ok) => {
    if (done) return
    done = true
    if (endClip === stop) endClip = null
    p.onended = p.onerror = null
    if (ok) onend?.()
    else fallback()
  }
  const stop = () => finish(true)
  endClip = stop
  p.onended = () => finish(true)
  p.onerror = () => finish(false)
  p.src = url
  p.defaultPlaybackRate = p.playbackRate = rate // Safari resets playbackRate when a new src loads
  p.preservesPitch = p.webkitPreservesPitch = true
  p.play().catch((e) => { if (e.name !== 'AbortError') finish(false) })
}

// Word clips through Web Audio: decoded once and kept in memory, so a tap plays at once (an <audio>
// element reloads the file every time), and the silence at the start of the recording is skipped.
// It also leaves the iPad's audio session alone, which an <audio> element takes over, pausing the
// stroke blips. Web Audio cannot slow a clip without lowering the voice, so the "slow" speed uses
// the <audio> element.
const decoded = new Map() // url → Promise<{ buf, start }>

function leadIn(buf) {
  const data = buf.getChannelData(0)
  let peak = 0
  for (let i = 0; i < data.length; i++) peak = Math.max(peak, Math.abs(data[i]))
  const threshold = peak * 0.05
  for (let i = 0; i < data.length; i++) {
    if (Math.abs(data[i]) > threshold) return Math.max(0, i / buf.sampleRate - 0.03)
  }
  return 0
}

function loadBuffer(url) {
  const ac = audioCtx()
  if (!ac) return Promise.reject(new Error('no Web Audio'))
  if (!decoded.has(url)) {
    const p = fetch(url)
      .then((r) => { if (!r.ok) throw new Error(`clip ${r.status}`); return r.arrayBuffer() })
      .then((data) => new Promise((ok, fail) => ac.decodeAudioData(data, ok, fail))) // callback form for older Safari
      .then((buf) => ({ buf, start: leadIn(buf) }))
    p.catch(() => decoded.delete(url)) // try again next time (e.g. was offline and not cached yet)
    decoded.set(url, p)
  }
  return decoded.get(url)
}

// Decode a screen's word clips ahead of time so the first tap is instant too.
export function preloadWords(family, texts) {
  if (typeof window === 'undefined') return
  for (const t of texts) {
    const url = clipFor(family, t)
    if (url) loadBuffer(url).catch(() => {})
  }
}

let source = null // the Web Audio clip now playing
function playBufferClip(url, onend, fallback) {
  let done = false
  const finish = (ok) => {
    if (done) return
    done = true
    if (endClip === stop) endClip = null
    if (ok) onend?.()
    else fallback()
  }
  const stop = () => {
    if (source) { try { source.stop() } catch { /* already stopped */ } source = null }
    finish(true)
  }
  endClip = stop
  loadBuffer(url).then(({ buf, start }) => {
    if (done) return // another sound was asked for meanwhile
    whenRunning((ac) => {
      if (done) return
      const src = ac.createBufferSource()
      src.buffer = buf
      src.connect(ac.destination)
      src.onended = () => { if (source === src) source = null; finish(true) }
      source = src
      src.start(0, start)
    })
  }, () => { if (!done) finish(false) })
}

// Speak `text`. `slower` is for single words (a little slower than the chosen speed).
export function speakWith(family, text, { lang, slower = false, onend } = {}) {
  stopClip()
  const url = typeof window !== 'undefined' && window.Audio ? clipFor(family, text) : null
  if (url) {
    const base = CLIP_SPEEDS[deviceVoice(family).rate] || CLIP_SPEEDS.normal
    if (canSpeak) window.speechSynthesis.cancel()
    const viaAudioEl = () => playClip(url, slower ? base * 0.9 : base, onend, () => speakTts(family, text, { lang, slower, onend }))
    if (slower && base === CLIP_SPEEDS.normal && audioCtx()) playBufferClip(url, onend, viaAudioEl)
    else viaAudioEl()
    return
  }
  speakTts(family, text, { lang, slower, onend })
}

function stopClip() {
  if (player && !player.paused) player.pause()
  endClip?.()
}

function speakTts(family, text, { lang, slower = false, onend } = {}) {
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
  stopClip()
  if (canSpeak) window.speechSynthesis.cancel()
}
