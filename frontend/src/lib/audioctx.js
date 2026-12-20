// One Web Audio context for the whole app (stroke blips, sound effects, recorded word clips).
// iPadOS starts a context suspended until a tap, and suspends or "interrupts" it again when the app
// goes to the background, when speech or an <audio> element takes the audio session, or after a
// while. A suspended context plays nothing, so every tap resumes it (installAudioUnlock).
let ctx = null
const listeners = new Set()

export function audioCtx() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return null
    ctx = new AC()
    ctx.onstatechange = () => listeners.forEach((f) => f(ctx.state))
  }
  return ctx
}

export function onAudioState(f) {
  listeners.add(f)
  if (ctx) f(ctx.state)
  return () => listeners.delete(f)
}

// Resume inside a tap. iOS also wants a (silent) sound started inside the gesture.
export function unlockAudio() {
  const ac = audioCtx()
  if (!ac || ac.state === 'running') return
  ac.resume().catch(() => {})
  try {
    const s = ac.createBufferSource()
    s.buffer = ac.createBuffer(1, 1, 22050)
    s.connect(ac.destination)
    s.start(0)
  } catch { /* audio unavailable */ }
}

// Run fn(ac) now if the context is running, else as soon as it resumes (a sound a little late beats none).
export function whenRunning(fn) {
  const ac = audioCtx()
  if (!ac) return
  if (ac.state === 'running') { fn(ac); return }
  ac.resume().then(() => { if (ac.state === 'running') fn(ac) }, () => {})
}

export function installAudioUnlock() {
  for (const ev of ['pointerdown', 'touchend', 'keydown']) {
    document.addEventListener(ev, unlockAudio, { capture: true, passive: true })
  }
}
