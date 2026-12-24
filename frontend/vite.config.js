import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  // Shown on the parent screen so you can tell which version a device is running.
  define: { __BUILD_TIME__: JSON.stringify(new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC') },
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      injectRegister: false, // registered in src/main.js
      includeAssets: ['icon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: '生字練習 Writing Practice',
        short_name: '生字練習',
        description: 'Practise Traditional Chinese character writing with an Apple Pencil.',
        lang: 'zh-Hant',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'any',
        background_color: '#f6f2e6',
        theme_color: '#2f7d5a',
        icons: [
          { src: 'icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' },
          { src: 'apple-touch-icon.png', sizes: '180x180', type: 'image/png' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,webmanifest,mp3}'], // mp3: sound effects in public/sounds
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//, /^\/socket\.io/, /^\/games\//], // games: own precached pages (iframe)
        cleanupOutdatedCaches: true,
        // The reward game is opened as /games/bubble-blaster.html?seconds=90&items=bomb: serve the
        // precached page whatever its options, so it opens offline.
        ignoreURLParametersMatching: [/^utm_/, /^fbclid$/, /^seconds$/, /^items$/],
        runtimeCaching: [
          {
            // Recorded read-aloud clips, saved ahead of time by lib/offline.js (cacheAudio). Safari asks
            // for audio in byte ranges, so cached clips must be served as ranges.
            urlPattern: ({ url }) => url.pathname.startsWith('/api/audio/'),
            handler: 'CacheFirst',
            options: {
              cacheName: 'audio-clips',
              rangeRequests: true,
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            urlPattern: ({ url }) => url.origin === 'https://fonts.googleapis.com',
            handler: 'StaleWhileRevalidate',
            options: { cacheName: 'google-fonts-css' },
          },
          {
            urlPattern: ({ url }) => url.origin === 'https://fonts.gstatic.com',
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts-files',
              cacheableResponse: { statuses: [0, 200] },
              expiration: { maxEntries: 300, maxAgeSeconds: 60 * 60 * 24 * 365 },
            },
          },
        ],
      },
    }),
  ],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:5000',
      '/socket.io': { target: 'http://127.0.0.1:5000', ws: true }, // Homework Quest live updates
    },
  },
})
