// Extrapolate a Quest snapshot to another moment within the same mode. Mirrors advance() in
// app/quest/replay.py exactly; tests/quest_vectors.json keeps the two in step.

export function advance(v, mode, rates, dt) {
  if (dt <= 0) return v
  if (mode === 'on') {
    v.focus_s += dt
    v.fog = Math.max(0, v.fog - rates.fog_out * dt)
    if (rates.fill_per_s > 0) {
      v.earned = Math.max(v.earned, Math.min(rates.fill_cap, v.earned + rates.fill_per_s * dt))
    }
  } else if (mode === 'off') {
    v.drift_s += dt
    v.fog = Math.min(1, v.fog + rates.fog_in * dt)
  }
  return v
}

export const shown = (earned, fog, drain) => earned * (1 - drain * fog)

/** Values of `snap` at server time `serverNowMs`: {fog, earned, shown, focus_s, drift_s}. */
export function valuesAt(snap, serverNowMs) {
  const v = { fog: snap.fog, earned: snap.earned, focus_s: snap.stats.focus_s, drift_s: snap.stats.drift_s }
  advance(v, snap.mode, snap.rates, (serverNowMs - snap.server_now_ms) / 1000)
  v.shown = shown(v.earned, v.fog, snap.rates.drain)
  return v
}
