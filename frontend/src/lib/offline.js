// Offline-first student data (CLAUDE.md §5).
//  - The bundle (decks → sets → items → words, settings, stroke data) lives in IndexedDB.
//  - Attempts go to an IndexedDB outbox first, then are POSTed in batches with retry + backoff.
//  - On reconnect: flush the outbox, then fetch bundle changes (ETag / If-None-Match).
import { reactive } from 'vue'
import { api, ApiError } from '../api.js'
import * as idb from './db.js'
import { uuid } from './util.js'
import { clipUrl, setClips } from './voices.js'
import { flushShopUses, resetShop } from './shop.js'

export const offline = reactive({
  loaded: false,
  bundle: null,
  best: {}, // 'item:12' → { trace: 1, write: 3 }
  online: navigator.onLine,
  syncing: false,
  pending: 0,
  lastSync: null,
  error: null,
  signedOut: false,
  swReady: false,
  audioMissing: 0, // recorded clips not yet saved on this device
})

// Recorded clips: the service worker serves /api/audio/ from this cache (vite.config.js), and we
// fill it ahead of time so read-aloud works offline. Clip files never change (named by content).
const AUDIO_CACHE = 'audio-clips'
let audioRun = 0

export async function cacheAudio() {
  const ids = [...new Set((offline.bundle?.sets || []).flatMap((s) => Object.values(s.audio || {})))]
  if (!('caches' in window)) return
  const run = ++audioRun
  const cache = await caches.open(AUDIO_CACHE)
  const have = new Set((await cache.keys()).map((r) => new URL(r.url).pathname))
  const urls = ids.map(clipUrl)
  const missing = urls.filter((u) => !have.has(u))
  offline.audioMissing = missing.length
  for (let i = 0; i < missing.length && run === audioRun; i += 6) {
    await Promise.all(missing.slice(i, i + 6).map((u) => cache.add(u).then(
      () => { offline.audioMissing -= 1 }, () => {})))
  }
  // Drop clips no set uses any more (e.g. a story was edited and re-recorded).
  const keep = new Set(urls)
  for (const path of have) if (!keep.has(path)) await cache.delete(path)
}

let retryTimer = null
let backoff = 2000

export async function loadLocal() {
  const [bundle, best, lastSync, pending] = await Promise.all([
    idb.kvGet('bundle'), idb.kvGet('best'), idb.kvGet('lastSync'), idb.outboxCount(),
  ])
  offline.bundle = bundle || null
  setClips(offline.bundle?.sets)
  cacheAudio().catch(() => {}) // counts clips still missing (and fetches them if online)
  offline.best = best || {}
  offline.lastSync = lastSync || null
  offline.pending = pending
  offline.loaded = true
}

function mergeBest(server) {
  const out = { ...offline.best }
  for (const [k, modes] of Object.entries(server || {})) {
    out[k] = { ...(out[k] || {}) }
    for (const [m, s] of Object.entries(modes)) out[k][m] = Math.max(out[k][m] || 0, s)
  }
  offline.best = out
  return idb.kvSet('best', JSON.parse(JSON.stringify(out)))
}

export function bestFor(key) {
  const m = offline.best[key] || {}
  return Math.max(m.trace || 0, m.write || 0, m.spell || 0) // spell: English words
}

// Best stars for one mode, e.g. bestOf('para:1203', 'gap') for a 課文 exercise.
export function bestOf(key, mode) {
  return offline.best[key]?.[mode] || 0
}

function scheduleRetry() {
  clearTimeout(retryTimer)
  retryTimer = setTimeout(() => sync(), backoff)
  backoff = Math.min(backoff * 2, 5 * 60 * 1000)
}

async function flushSettings() {
  const pendingSettings = await idb.kvGet('pendingSettings')
  if (!pendingSettings) return
  try {
    await api('/student/settings', { method: 'PUT', body: pendingSettings })
  } catch (e) {
    if (e.status !== 403) throw e // 403: the parent PIN changed since; drop the stale change
  }
  await idb.kvDel('pendingSettings')
}

export async function flushOutbox() {
  const all = await idb.outboxAll()
  for (let i = 0; i < all.length; i += 100) {
    const chunk = all.slice(i, i + 100)
    const res = await api('/attempts/batch', { method: 'POST', body: { attempts: chunk } })
    await idb.outboxDelete(res.accepted)
    // Drop anything the server rejected as invalid so it does not block the queue forever.
    const rejected = chunk.map((a) => a.id).filter((id) => !res.accepted.includes(id))
    if (rejected.length) await idb.outboxDelete(rejected)
    await mergeBest(res.best)
  }
  offline.pending = await idb.outboxCount()
}

async function fetchBundle() {
  const etag = await idb.kvGet('bundleEtag')
  const res = await api('/bundle', { raw: true, headers: etag ? { 'If-None-Match': etag } : {} })
  if (res.status === 401) throw new ApiError(401, 'signed out')
  if (res.status === 304) return
  if (!res.ok) throw new ApiError(res.status, 'Could not download practice data.')
  const data = await res.json()
  const { best, ...bundle } = data
  await idb.kvSet('bundle', bundle)
  await idb.kvSet('bundleEtag', res.headers.get('ETag'))
  offline.bundle = bundle
  setClips(bundle.sets)
  await mergeBest(best)
}

export async function sync() {
  if (offline.syncing) return
  offline.online = navigator.onLine
  if (!offline.online) return
  offline.syncing = true
  offline.error = null
  try {
    await flushSettings()
    await flushOutbox()
    await flushShopUses()
    await fetchBundle()
    cacheAudio().catch(() => {}) // in the background; retried at the next sync
    offline.lastSync = new Date().toISOString()
    await idb.kvSet('lastSync', offline.lastSync)
    offline.signedOut = false
    backoff = 2000
  } catch (e) {
    if (e.status === 401) {
      offline.signedOut = true
    } else {
      offline.error = e.message
      scheduleRetry()
    }
  } finally {
    offline.syncing = false
  }
}

// settings: what the screen really used, when it differs from the parent's (e.g. the Test level).
export async function recordAttempt({ targetType, targetId, mode, mistakes, stars, durationMs, settings }) {
  const used = settings || offline.bundle?.settings
  const attempt = {
    id: uuid(),
    target_type: targetType,
    target_id: targetId,
    mode,
    mistakes,
    stars,
    duration_ms: Math.round(durationMs),
    settings_snapshot: used ? JSON.parse(JSON.stringify(used)) : null,
    client_created_at: new Date().toISOString(),
  }
  await idb.outboxAdd(attempt)
  offline.pending += 1
  if (stars > 0) await mergeBest({ [`${targetType}:${targetId}`]: { [mode]: stars } })
  if (navigator.onLine) setTimeout(() => sync(), 300)
}

// Parent changed settings on the device (PIN already checked locally).
export async function saveSettingsOnDevice(settings, parentPin) {
  // Plain copy: IndexedDB cannot store Vue's reactive proxies (DataCloneError).
  const plain = JSON.parse(JSON.stringify(settings))
  offline.bundle = { ...offline.bundle, settings: plain }
  await idb.kvSet('bundle', JSON.parse(JSON.stringify(offline.bundle)))
  await idb.kvSet('pendingSettings', { settings: plain, parent_pin: parentPin })
  sync()
}

export async function signOutDevice() {
  await idb.clearAll()
  Object.assign(offline, { bundle: null, best: {}, pending: 0, lastSync: null })
  resetShop()
  setClips([])
}

// Every character used by the bundle has stroke data, recorded clips are saved, and the app shell
// is cached.
export function readyOffline() {
  const b = offline.bundle
  if (!b || !offline.swReady || offline.audioMissing > 0) return false
  return [...Object.values(b.strokes || {}), ...Object.values(b.strokes_ja || {})].every(Boolean)
}

export function startAutoSync() {
  window.addEventListener('online', () => { offline.online = true; backoff = 2000; sync() })
  window.addEventListener('offline', () => { offline.online = false })
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') sync()
  })
  setInterval(() => { if (offline.pending) sync() }, 60 * 1000)
}

export const newId = uuid
