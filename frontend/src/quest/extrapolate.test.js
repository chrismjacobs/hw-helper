// Run: node --test src/quest/   (from frontend/). Same vectors as tests/test_quest.py.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { valuesAt } from './extrapolate.js'

const { vectors } = JSON.parse(readFileSync(new URL('../../../tests/quest_vectors.json', import.meta.url), 'utf8'))
const close = (a, b, what) => assert.ok(Math.abs(a - b) < 1e-9, `${what}: ${a} != ${b}`)

for (const vec of vectors) {
  test(vec.name, () => {
    const s1 = vec.snapshot_t1
    const snap = { mode: s1.mode, server_now_ms: vec.t1, fog: s1.fog, earned: s1.earned, rates: s1.rates,
                   stats: { focus_s: s1.focus_s, drift_s: s1.drift_s }, rings: s1.rings ?? 0, full_s: s1.full_s ?? 0 }
    const v = valuesAt(snap, vec.t2)
    for (const k of ['fog', 'earned', 'shown', 'focus_s', 'drift_s']) close(v[k], vec.expect_t2[k], k)
    if ('rings' in vec.expect_t2) assert.equal(v.rings, vec.expect_t2.rings, 'rings')
  })
}
