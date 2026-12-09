import { createRouter, createWebHistory } from 'vue-router'
import { session, refreshMe } from './session.js'
import { offline } from './lib/offline.js'

const SCREEN_FOR_LANG = { practice: 'spell', spell: 'practice', reading: 'story', story: 'reading' }
const EN_SCREENS = new Set(['spell', 'story'])

const routes = [
  { path: '/', name: 'home', component: () => import('./views/student/Home.vue'), meta: { student: true } },
  { path: '/practice/:setId', name: 'practice', component: () => import('./views/student/Practice.vue'), meta: { student: true }, props: true },
  { path: '/reading/:setId', name: 'reading', component: () => import('./views/student/Reading.vue'), meta: { student: true }, props: true },
  { path: '/spell/:setId', name: 'spell', component: () => import('./views/student/Spell.vue'), meta: { student: true }, props: true },
  { path: '/story/:setId', name: 'story', component: () => import('./views/student/Story.vue'), meta: { student: true }, props: true },
  { path: '/parent', name: 'parent-gate', component: () => import('./views/student/ParentGate.vue'), meta: { student: true } },
  { path: '/join', name: 'join', component: () => import('./views/student/Join.vue') },
  { path: '/ja-test', name: 'ja-test', component: () => import('./views/JaTest.vue') },
  { path: '/admin/login', name: 'login', component: () => import('./views/admin/Login.vue') },
  { path: '/admin', name: 'admin', component: () => import('./views/admin/Dashboard.vue'), meta: { adult: true } },
  { path: '/admin/students/:id/settings', name: 'student-settings', component: () => import('./views/admin/StudentSettings.vue'), meta: { adult: true }, props: true },
  { path: '/admin/students/:id/progress', name: 'progress', component: () => import('./views/admin/Progress.vue'), meta: { adult: true }, props: true },
  { path: '/admin/sets', name: 'sets', component: () => import('./views/admin/Sets.vue'), meta: { adult: true } },
  { path: '/admin/sets/new', name: 'set-new', component: () => import('./views/admin/SetEdit.vue'), meta: { adult: true } },
  { path: '/admin/sets/:id', name: 'set-edit', component: () => import('./views/admin/SetEdit.vue'), meta: { adult: true }, props: true },
  { path: '/admin/scan', name: 'scan', component: () => import('./views/admin/Scan.vue'), meta: { adult: true } },
  { path: '/admin/decks', name: 'decks', component: () => import('./views/admin/Decks.vue'), meta: { adult: true } },
  { path: '/admin/decks/:id/slides', name: 'slides', component: () => import('./views/admin/Slides.vue'), meta: { adult: true }, props: true },
  { path: '/admin/strokes', name: 'strokes', component: () => import('./views/admin/Strokes.vue'), meta: { adult: true } },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach(async (to) => {
  if (!session.checked) await refreshMe()
  if (to.meta.adult && !session.adult) return { name: 'login', query: { next: to.fullPath } }
  if (to.meta.student && !session.student) return session.adult ? { name: 'admin' } : { name: 'join' }
  // English sets have their own screens (spelling, story); send old or mistyped links to the right one.
  const other = SCREEN_FOR_LANG[to.name]
  if (other) {
    const s = offline.bundle?.sets.find((x) => String(x.id) === to.params.setId)
    if (s && (s.lang === 'en') !== EN_SCREENS.has(to.name)) return { name: other, params: to.params, query: to.query }
  }
})
