// Recorded sound effects (files in public/sounds/, precached by the service worker so they work offline).
// Played through Web Audio: one tap unlocks every effect, and playback starts without delay.
// Browsers block sound until the page has been tapped once; `sfx.ready` tells you whether that has happened.
import { reactive } from 'vue'

const FILES = {
  extraLife: '/sounds/extra_life.mp3',
  ring: '/sounds/ring.mp3', // Homework Quest: a golden ring collected (played backwards: one lost)
}

export const sfx = reactive({ ready: false, on: true })

let ctx = null
const buffers = {}

function context() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return null
    ctx = new AC()
    ctx.onstatechange = () => { sfx.ready = ctx.state === 'running' }
    sfx.ready = ctx.state === 'running'
  }
  return ctx
}

// Fetch and decode effects ahead of time so the first play isn't late.
export function preloadSfx(names = Object.keys(FILES)) {
  const ac = context()
  if (!ac) return
  for (const name of names) {
    if (buffers[name]) continue
    buffers[name] = fetch(FILES[name])
      .then((r) => r.arrayBuffer())
      .then((data) => new Promise((ok, fail) => ac.decodeAudioData(data, ok, fail))) // callback form for older Safari
      .catch(() => { delete buffers[name]; return null })
  }
}

// Call from a tap/click handler.
export function unlockSfx() {
  const ac = context()
  if (!ac || ac.state === 'running') return
  ac.resume().catch(() => {})
  // iOS also wants a sound started inside the gesture.
  const s = ac.createBufferSource()
  s.buffer = ac.createBuffer(1, 1, 22050)
  s.connect(ac.destination)
  s.start(0)
}

const reversed = {} // name -> the effect's buffer played backwards (made once)
function reverseOf(ac, name, buf) {
  if (!reversed[name]) {
    const r = ac.createBuffer(buf.numberOfChannels, buf.length, buf.sampleRate)
    for (let c = 0; c < buf.numberOfChannels; c++) r.getChannelData(c).set(Array.from(buf.getChannelData(c)).reverse())
    reversed[name] = r
  }
  return reversed[name]
}

// { volume, reverse, at }: at = seconds from now (for evenly spaced runs, e.g. one ring per coin).
export async function playSfx(name, { volume = 1, reverse = false, at = 0 } = {}) {
  if (!sfx.on || !FILES[name]) return
  const ac = context()
  if (!ac) return
  preloadSfx([name])
  const buf = await buffers[name]
  if (!buf || ac.state !== 'running') return
  const src = ac.createBufferSource()
  const gain = ac.createGain()
  gain.gain.value = volume
  src.buffer = reverse ? reverseOf(ac, name, buf) : buf
  src.connect(gain).connect(ac.destination)
  src.start(ac.currentTime + Math.max(0, at))
}
