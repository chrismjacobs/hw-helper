// App updates. The service worker serves the saved app first, and a new version installs in the
// background and then reloads the page (registerType 'autoUpdate'). These helpers let a page ask for
// that update straight away, or throw the saved app away entirely.
import { reactive } from 'vue'

export const sw = reactive({ reg: null })

/** Ask the server for a newer version. Resolves true if one is installing: the page will reload
 * itself at the same address when it takes over. Resolves false if this is already the latest. */
export async function checkForUpdate(timeoutMs = 8000) {
  // No controller: this page came straight from the server, so it already is the latest version
  // (a first install doesn't reload the page either).
  if (!navigator.serviceWorker?.controller || !navigator.onLine) return false
  const reg = sw.reg || (await navigator.serviceWorker.getRegistration())
  if (!reg) return false
  try { await Promise.race([reg.update(), new Promise((_, no) => setTimeout(no, timeoutMs))]) } catch { return false }
  return !!(reg.installing || reg.waiting)
}

/** Drop the saved app (service worker + precached files) and reload from the server. Keeps the
 * offline bundle, unsynced attempts (IndexedDB) and recorded audio clips. */
export async function hardReset() {
  try {
    const regs = (await navigator.serviceWorker?.getRegistrations?.()) || []
    await Promise.all(regs.map((r) => r.unregister()))
    const names = (await globalThis.caches?.keys?.()) || []
    await Promise.all(names.filter((n) => n.startsWith('workbox-precache')).map((n) => caches.delete(n)))
  } finally {
    location.reload()
  }
}
