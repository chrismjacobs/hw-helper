// Who is signed in. Offline, fall back to the cached bundle so the child can keep practising.
import { reactive } from 'vue'
import { get } from './api.js'
import { offline } from './lib/offline.js'

export const session = reactive({ checked: false, adult: null, student: null, offlineMode: false })

export async function refreshMe() {
  try {
    const me = await get('/me')
    session.adult = me.adult
    session.student = me.student
    session.offlineMode = false
  } catch (e) {
    if (e.status === 0 && offline.bundle) {
      session.student = offline.bundle.student
      session.offlineMode = true
    }
  }
  session.checked = true
  return session
}
