// Tiny Web Audio tones (no audio files needed offline), on the app's shared audio context.
import { whenRunning } from './audioctx.js'

export const sound = { on: true }

function tone(f, d = 0.12, when = 0) {
  if (!sound.on) return
  try {
    whenRunning((ac) => {
      const o = ac.createOscillator()
      const g = ac.createGain()
      const t = ac.currentTime + when
      o.type = 'triangle'
      o.frequency.value = f
      g.gain.setValueAtTime(0.0001, t)
      g.gain.exponentialRampToValueAtTime(0.2, t + 0.01)
      g.gain.exponentialRampToValueAtTime(0.0001, t + d)
      o.connect(g).connect(ac.destination)
      o.start(t)
      o.stop(t + d + 0.02)
    })
  } catch { /* audio unavailable */ }
}

export const tick = () => tone(660, 0.05)
export const ding = () => tone(880)
export const oops = () => tone(220, 0.18)
export const next = () => tone(988, 0.1)
export const fanfare = () => [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.22, i * 0.12))
