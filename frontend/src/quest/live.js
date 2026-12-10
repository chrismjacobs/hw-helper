// Live Quest state for one student: a Socket.IO connection that receives full snapshots, plus a
// clock offset so every screen extrapolates with server time. Reconnects by itself; the server sends
// the current snapshot on every (re)connect, so a reload is always back in exact sync.
import { reactive } from 'vue'
import { io } from 'socket.io-client'

export function connectQuest(auth) {
  const live = reactive({
    snap: null,
    connected: false,
    disconnectedSince: Date.now(),
    offsetMs: 0, // server time - local time
    error: '',
  })
  const socket = io({ auth, transports: ['websocket', 'polling'], reconnectionDelayMax: 10000 })
  socket.on('connect', () => { live.connected = true; live.disconnectedSince = null; live.error = '' })
  socket.on('disconnect', () => { live.connected = false; live.disconnectedSince = Date.now() })
  socket.on('connect_error', (e) => { live.error = e.message || 'Cannot connect' })
  socket.on('snapshot', (snap) => setSnap(live, snap))
  socket.on('presence', (p) => { if (live.snap) live.snap.presence = p })
  live.close = () => socket.close()
  return live
}

/** Use a snapshot from any source (a socket push or an HTTP response). */
export function setSnap(live, snap) {
  live.offsetMs = snap.server_now_ms - Date.now()
  live.snap = snap
}

export const serverNow = (live) => Date.now() + live.offsetMs
