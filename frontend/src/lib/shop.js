// Bubble Blaster shop: helpers bought with Homework Quest rings on the 測驗 Test start screen
// (app/api/shop.py). Buying needs the server (it checks the ring balance). The items held are
// kept on the device too, so they can be used in a reward round offline; a used item is queued
// ({item, id}) and sent at the next sync. `id` is the purchase, so a late send is harmless.
import { reactive } from 'vue'
import { api } from '../api.js'
import * as idb from './db.js'

export const SHOP_ITEMS = [
  { key: 'bomb', icon: '💣', name: 'Bomb 炸彈', about: 'Pops every bubble at once 全部爆破' },
  { key: 'shield', icon: '🛡', name: 'Force field 防護罩', about: '7 seconds of smashing through 衝過泡泡' },
  { key: 'time', icon: '⏱', name: '+30 seconds 加時', about: 'A longer game round 多玩30秒' },
]

export const shop = reactive({
  loaded: false,
  rings: null, // null = not known yet (never online)
  items: { bomb: null, shield: null, time: null }, // purchase id or null
  prices: null,
  busy: false,
  error: '',
})

let local = null

async function save() {
  await idb.kvSet('shop', JSON.parse(JSON.stringify({ rings: shop.rings, items: shop.items, prices: shop.prices })))
}

function apply(state) {
  shop.rings = state.rings
  shop.prices = state.prices
  shop.items = { ...state.items }
  return save()
}

export function loadShopLocal() {
  local ||= idb.kvGet('shop').then((s) => {
    if (s) Object.assign(shop, { rings: s.rings ?? null, items: { ...shop.items, ...s.items }, prices: s.prices || null })
    shop.loaded = true
  })
  return local
}

/** Send queued "used" items. Throws when offline, so the caller's retry runs again later. */
export async function flushShopUses() {
  const queue = (await idb.kvGet('shopUses')) || []
  if (!queue.length) return
  let state = null
  for (const u of queue) state = await api('/shop/use', { method: 'POST', body: u })
  // Keep anything queued while these were being sent.
  const sent = new Set(queue.map((u) => u.id))
  await idb.kvSet('shopUses', ((await idb.kvGet('shopUses')) || []).filter((u) => !sent.has(u.id)))
  if (state) await applyKeepingUsed(state)
}

// The server's state, except items this device has used but not sent yet stay used.
async function applyKeepingUsed(state) {
  const queue = (await idb.kvGet('shopUses')) || []
  const items = { ...state.items }
  for (const u of queue) if (items[u.item] === u.id) items[u.item] = null
  return apply({ ...state, items })
}

export async function refreshShop() {
  await loadShopLocal()
  if (!navigator.onLine) return
  try {
    await flushShopUses()
    await applyKeepingUsed(await api('/shop'))
    shop.error = ''
  } catch { /* offline or server asleep: keep what the device knows */ }
}

export async function buyItem(item) {
  if (shop.busy) return false
  shop.busy = true
  shop.error = ''
  try {
    await applyKeepingUsed(await api('/shop/buy', { method: 'POST', body: { item } }))
    return true
  } catch (e) {
    shop.error = e.status === 0 ? 'The shop needs Wi-Fi. 商店需要網路。' : e.message
    if (e.status === 409) refreshShop()
    return false
  } finally {
    shop.busy = false
  }
}

/** Used in a game: gone from the device at once, and sent to the server when online. */
export async function useItem(item) {
  await loadShopLocal()
  const id = shop.items[item]
  if (!id) return
  shop.items = { ...shop.items, [item]: null }
  await save()
  const queue = (await idb.kvGet('shopUses')) || []
  queue.push({ item, id })
  await idb.kvSet('shopUses', queue)
  if (navigator.onLine) flushShopUses().catch(() => {})
}

// Signed out: the device's storage was cleared, so forget the copy in memory too.
export function resetShop() {
  local = null
  Object.assign(shop, { loaded: false, rings: null, items: { bomb: null, shield: null, time: null }, prices: null, error: '' })
}

export const heldItems = () => SHOP_ITEMS.map((i) => i.key).filter((k) => shop.items[k])
