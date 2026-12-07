// IndexedDB: the offline bundle, local best stars, and the attempts outbox.
import { openDB } from 'idb'

const dbp = openDB('shengzi', 1, {
  upgrade(db) {
    db.createObjectStore('kv')
    db.createObjectStore('outbox', { keyPath: 'id' })
  },
})

export async function kvGet(key) {
  return (await dbp).get('kv', key)
}
export async function kvSet(key, value) {
  return (await dbp).put('kv', value, key)
}
export async function kvDel(key) {
  return (await dbp).delete('kv', key)
}
export async function outboxAdd(attempt) {
  return (await dbp).put('outbox', attempt)
}
export async function outboxAll() {
  return (await dbp).getAll('outbox')
}
export async function outboxCount() {
  return (await dbp).count('outbox')
}
export async function outboxDelete(ids) {
  const tx = (await dbp).transaction('outbox', 'readwrite')
  await Promise.all([...ids.map((id) => tx.store.delete(id)), tx.done])
}
export async function clearAll() {
  const db = await dbp
  await db.clear('kv')
  await db.clear('outbox')
}
