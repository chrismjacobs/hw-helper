// Extrapolate a Quest snapshot to another moment within the same mode. Mirrors advance() in
// app/quest/replay.py exactly; tests/quest_vectors.json keeps the two in step.

const EPS = 1e-9

export function ringsLost(fullBefore, fullAfter, every) {
  if (every <= 0) return 0
  return Math.floor(fullAfter / every + EPS) - Math.floor(fullBefore / every + EPS)
}

export function advance(v, mode, rates, dt) {
  if (dt <= 0) return v
  if (mode === 'on') {
    v.focus_s += dt
    v.fog = Math.max(0, v.fog - rates.fog_out * dt)
    if (v.fog < 1) v.full_s = 0
    if (rates.fill_per_s > 0) {
      v.earned = Math.max(v.earned, Math.min(rates.fill_cap, v.earned + rates.fill_per_s * dt))
    }
  } else if (mode === 'off') {
    v.drift_s += dt
    const f0 = v.fog
    v.fog = Math.min(1, f0 + rates.fog_in * dt)
    let before, after
    if (f0 >= 1) { before = v.full_s; after = v.full_s + dt }
    else if (rates.fog_in > 0 && (1 - f0) / rates.fog_in < dt) { before = 0; after = dt - (1 - f0) / rates.fog_in }
    else return v
    v.rings = Math.max(0, v.rings - ringsLost(before, after, rates.ring_loss_s ?? 10))
    v.full_s = after
  }
  return v
}

export const shown = (earned, fog, drain) => earned * (1 - drain * fog)

/** Values of `snap` at server time `serverNowMs`: {fog, earned, shown, focus_s, drift_s, rings, full_s}. */
export function valuesAt(snap, serverNowMs) {
  const v = { fog: snap.fog, earned: snap.earned, focus_s: snap.stats.focus_s, drift_s: snap.stats.drift_s,
              rings: snap.rings ?? 0, full_s: snap.full_s ?? 0 }
  advance(v, snap.mode, snap.rates, (serverNowMs - snap.server_now_ms) / 1000)
  v.shown = shown(v.earned, v.fog, snap.rates.drain)
  return v
}

/** The current level's clock at server time `serverNowMs`: {left_s, rings} (rings for passing it now), or null. */
export function levelClockAt(snap, serverNowMs) {
  const c = snap?.level_clock
  if (!c || c.started_ms == null) return null
  const at = c.stopped_ms ?? serverNowMs // paused: the clock stands still
  const left = Math.max(0, c.secs - (at - c.started_ms) / 1000)
  return { left_s: left, rings: c.ring_secs > 0 ? Math.floor(left / c.ring_secs + EPS) : 0 }
}
