import { createRouter, createWebHistory } from 'vue-router'
import { session, refreshMe } from './session.js'
import { offline } from './lib/offline.js'

// Each set language has its own screens: [practice screen, story screen].
const SCREENS = { zh: ['practice', 'reading'], en: ['spell', 'story'], ja: ['japanese', 'japanese'] }
const IS_STORY = new Set(['reading', 'story'])

const routes = [
  { path: '/', name: 'home', component: () => import('./views/student/Home.vue'), meta: { student: true } },
  { path: '/practice/:setId', name: 'practice', component: () => import('./views/student/Practice.vue'), meta: { student: true }, props: true },
  { path: '/reading/:setId', name: 'reading', component: () => import('./views/student/Reading.vue'), meta: { student: true }, props: true },
  { path: '/spell/:setId', name: 'spell', component: () => import('./views/student/Spell.vue'), meta: { student: true }, props: true },
  { path: '/story/:setId', name: 'story', component: () => import('./views/student/Story.vue'), meta: { student: true }, props: true },
  { path: '/japanese/:setId', name: 'japanese', component: () => import('./views/student/Japanese.vue'), meta: { student: true }, props: true },
  { path: '/test/:setId', name: 'test', component: () => import('./views/student/Test.vue'), meta: { student: true }, props: true },
  { path: '/parent', name: 'parent-gate', component: () => import('./views/student/ParentGate.vue'), meta: { student: true } },
  { path: '/join', name: 'join', component: () => import('./views/student/Join.vue') },
  { path: '/ja-test', name: 'ja-test', component: () => import('./views/JaTest.vue') },
  { path: '/login', name: 'login', component: () => import('./views/admin/Login.vue'), alias: '/admin/login' },
  { path: '/admin', name: 'admin', component: () => import('./views/admin/Dashboard.vue'), meta: { adult: true } },
  { path: '/admin/students/:id/settings', name: 'student-settings', component: () => import('./views/admin/StudentSettings.vue'), meta: { adult: true }, props: true },
  { path: '/admin/students/:id/progress', name: 'progress', component: () => import('./views/admin/Progress.vue'), meta: { adult: true }, props: true },
  { path: '/admin/sets', name: 'sets', component: () => import('./views/admin/Sets.vue'), meta: { adult: true, master: true } },
  { path: '/admin/sets/new', name: 'set-new', component: () => import('./views/admin/SetEdit.vue'), meta: { adult: true, master: true } },
  { path: '/admin/sets/:id', name: 'set-edit', component: () => import('./views/admin/SetEdit.vue'), meta: { adult: true, master: true }, props: true },
  { path: '/admin/scan', name: 'scan', component: () => import('./views/admin/Scan.vue'), meta: { adult: true, master: true } },
  { path: '/admin/decks', name: 'decks', component: () => import('./views/admin/Decks.vue'), meta: { adult: true, master: true } },
  { path: '/admin/decks/:id/slides', name: 'slides', component: () => import('./views/admin/Slides.vue'), meta: { adult: true, master: true }, props: true },
  { path: '/admin/strokes', name: 'strokes', component: () => import('./views/admin/Strokes.vue'), meta: { adult: true, master: true } },
  // Homework Quest: parent remote + setup (adult login), and the desk display (its link is the key).
  { path: '/quest', name: 'quest', component: () => import('./views/quest/Remote.vue'), meta: { adult: true, master: true } },
  { path: '/quest/setup', name: 'quest-setup', component: () => import('./views/quest/Setup.vue'), meta: { adult: true, master: true } },
  { path: '/quest/rings', name: 'quest-rings', component: () => import('./views/quest/Rings.vue'), meta: { adult: true, master: true } },
  { path: '/quest/display/:token', name: 'quest-display', component: () => import('./views/quest/Display.vue'), props: true },
  // Unknown address: look for a newer app version first (see NotFound.vue), don't redirect it away.
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./views/NotFound.vue') },
]

export const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach(async (to) => {
  if (!session.checked) await refreshMe()
  if (to.meta.adult) {
    if (!session.adult) return { name: 'login', query: { next: to.fullPath } }
    // Child mode: the parent site is behind the parent PIN.
    if (session.student) return { name: 'parent-gate', query: { next: to.fullPath } }
    if (to.meta.master && !session.adult.is_master) return { name: 'admin' }
  }
  if (to.meta.student && !session.student) return session.adult ? { name: 'admin' } : { name: 'login' }
  // English and Japanese sets have their own screens; send old or mistyped links to the right one.
  if (['practice', 'reading', 'spell', 'story', 'japanese'].includes(to.name)) {
    const s = offline.bundle?.sets.find((x) => String(x.id) === to.params.setId)
    const want = s && (SCREENS[s.lang] || SCREENS.zh)[IS_STORY.has(to.name) ? 1 : 0]
    if (want && want !== to.name) {
      const query = want === 'japanese' && IS_STORY.has(to.name) ? { ...to.query, tab: 'story' } : to.query
      return { name: want, params: to.params, query }
    }
  }
})
