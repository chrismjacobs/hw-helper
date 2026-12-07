import { createApp } from 'vue'
import { registerSW } from 'virtual:pwa-register'
import App from './App.vue'
import { router } from './router.js'
import { offline, loadLocal, startAutoSync } from './lib/offline.js'
import './styles.css'

registerSW({ immediate: true })
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.ready.then(() => { offline.swReady = true })
}
// Ask the browser to keep our storage (helps Safari keep the offline bundle).
navigator.storage?.persist?.().catch(() => {})

loadLocal().then(() => {
  startAutoSync()
  createApp(App).use(router).mount('#app')
})
