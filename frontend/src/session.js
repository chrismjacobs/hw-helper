// Who is signed in. Offline, fall back to the cached bundle so the child can keep practising.
//
// One adult login, two modes on the device (docs/decisions.md):
//  - parent mode: adult only in the session → the parent site.
//  - child mode: adult + student in the session → the child's screens. Parent screens need the
//    parent PIN, which drops the student from the session (POST /auth/parent-mode).
import { reactive } from 'vue'
import { get, post } from './api.js'
import { offline, signOutDevice, sync } from './lib/offline.js'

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

// Hand the device to one of the adult's children. Practice results still waiting to upload from
// a different child are sent first (under that child) so switching never loses them.
export async function enterChildMode(studentId) {
  const prev = offline.bundle?.student?.id
  if (prev && prev !== studentId) {
    if (offline.pending) {
      try {
        await post('/auth/child-mode', { student_id: prev })
        await sync()
      } catch { /* not this adult's child any more: fall through to the warning */ }
      if (offline.pending && !confirm(`${offline.pending} practice results from another child have not synced and will be lost. Switch anyway?`)) return false
    }
    await signOutDevice()
  }
  const r = await post('/auth/child-mode', { student_id: studentId })
  session.student = r.student
  return true
}

// Back to the parent site from child mode. The PIN is checked again on the server.
export async function enterParentMode(pin) {
  if (offline.pending) await sync() // upload this child's results while their session is active
  const r = await post('/auth/parent-mode', { pin })
  session.adult = r.adult
  session.student = null
}
