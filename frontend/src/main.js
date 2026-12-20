import { createApp } from 'vue'
import { registerSW } from 'virtual:pwa-register'
import App from './App.vue'
import { router } from './router.js'
import { offline, loadLocal, startAutoSync } from './lib/offline.js'
import { sw } from './lib/update.js'
import { installAudioUnlock } from './lib/audioctx.js'
import './styles.css'

// A Home Screen app on iPad is usually resumed rather than relaunched, and the browser only checks for
// a new version on a full load. So also check whenever the app comes back to the foreground, and every
// 30 minutes. With autoUpdate a new version installs and the page reloads (attempts are already in
// IndexedDB, so nothing is lost).
registerSW({
  immediate: true,
  onRegisteredSW(_url, reg) {
    if (!reg) return
    sw.reg = reg
    const check = () => { if (navigator.onLine) reg.update().catch(() => {}) }
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') check() })
    setInterval(check, 30 * 60 * 1000)
  },
})
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.ready.then(() => { offline.swReady = true })
}
// Ask the browser to keep our storage (helps Safari keep the offline bundle).
navigator.storage?.persist?.().catch(() => {})
// Every tap wakes the audio context iPadOS may have paused, so stroke blips and words always play.
installAudioUnlock()

loadLocal().then(() => {
  startAutoSync()
  createApp(App).use(router).mount('#app')
})
