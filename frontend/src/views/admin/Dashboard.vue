<script setup>
// Groups (families / classes) and their students: QR login links, picture PINs, settings, progress.
import { onMounted, ref } from 'vue'
import QRCode from 'qrcode'
import { del, get, patch, post, put } from '../../api.js'
import { useRouter } from 'vue-router'
import { enterChildMode, session } from '../../session.js'
import AdminNav from '../../components/AdminNav.vue'
import PicturePin from '../../components/PicturePin.vue'
import { hardReset } from '../../lib/update.js'

const router = useRouter()
const version = __BUILD_TIME__ // eslint-disable-line no-undef

const groups = ref([])
const avatars = ref([])
const newGroup = ref('')
const newStudent = ref({})
const qr = ref(null) // { student, url, dataUrl }
const pinFor = ref(null)
const parentPin = ref('')
const msg = ref('')
const error = ref('')

async function load() {
  const [g, a] = await Promise.all([get('/groups'), get('/avatars')])
  groups.value = g.groups
  avatars.value = a.avatars
  for (const gr of g.groups) newStudent.value[gr.id] ??= { nickname: '', avatar: a.avatars[gr.students.length % a.avatars.length] }
}

async function run(fn) {
  error.value = ''
  msg.value = ''
  try { await fn(); await load() } catch (e) { error.value = e.message }
}

const addGroup = () => run(async () => { await post('/groups', { name: newGroup.value }); newGroup.value = '' })
const addStudent = (g) => run(async () => {
  const d = newStudent.value[g.id] || {}
  await post(`/groups/${g.id}/students`, { nickname: d.nickname, avatar: d.avatar })
  delete newStudent.value[g.id]
})
const setAvatar = (s, avatar) => run(() => patch(`/students/${s.id}`, { avatar }))
const removeStudent = (s) => confirm(`Delete ${s.nickname} and all their practice history?`) && run(() => del(`/students/${s.id}`))
const removeGroup = (g) => confirm(`Delete ${g.name} and all its students?`) && run(() => del(`/groups/${g.id}`))
const newCode = (g) => confirm('Make a new join code? The old one stops working.') && run(() => patch(`/groups/${g.id}`, { new_join_code: true }))
const clearPin = (s) => run(() => patch(`/students/${s.id}`, { pin: null }))
const savePin = (pin) => run(async () => { await patch(`/students/${pinFor.value.id}`, { pin }); pinFor.value = null; msg.value = 'Picture PIN saved.' })

async function showQr(s, fresh = false) {
  await run(async () => {
    if (fresh) {
      if (!confirm('Make a new QR code? The old one stops working.')) return
      await patch(`/students/${s.id}`, { new_login_token: true })
    }
    const { url } = await get(`/students/${s.id}/qr`)
    qr.value = { student: s, url, dataUrl: await QRCode.toDataURL(url, { width: 360, margin: 1 }) }
  })
}

async function childMode(s) {
  error.value = ''
  try {
    if (await enterChildMode(s.id)) router.replace('/')
  } catch (e) { error.value = e.message }
}

async function saveParentPin() {
  await run(async () => {
    const r = await put('/auth/parent-pin', { pin: parentPin.value })
    session.adult = r.adult
    parentPin.value = ''
    msg.value = 'Parent PIN saved. Children\'s iPads pick it up at their next sync.'
  })
}

onMounted(load)
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Children 學生</h1>
    <p v-if="msg" class="badge ok">{{ msg }}</p>
    <p v-if="error" class="error">{{ error }}</p>

    <section v-for="g in groups" :key="g.id" class="card group">
      <div class="row head">
        <h2 style="margin:0">{{ g.name }}</h2>
        <span class="badge">Join code <b>{{ g.join_code }}</b></span>
        <button class="pill small" @click="newCode(g)">New code</button>
        <button class="pill small danger" @click="removeGroup(g)">Delete group</button>
      </div>
      <table>
        <tbody>
          <tr v-for="s in g.students" :key="s.id">
            <td class="who">
              <span class="av">{{ s.avatar }}</span> <b class="zh">{{ s.nickname }}</b>
              <div><select :value="s.avatar" aria-label="avatar" @change="setAvatar(s, $event.target.value)">
                <option v-for="a in avatars" :key="a" :value="a">{{ a }}</option>
              </select></div>
            </td>
            <td>
              <div class="row">
                <button class="pill small primary" @click="childMode(s)">▶ Child mode</button>
                <button class="pill small" @click="showQr(s)">QR login</button>
                <button class="pill small" @click="pinFor = s">{{ s.has_pin ? 'Change' : 'Set' }} picture PIN</button>
                <button v-if="s.has_pin" class="pill small" @click="clearPin(s)">Remove PIN</button>
                <router-link class="pill small" :to="`/admin/students/${s.id}/settings`">Settings</router-link>
                <router-link class="pill small" :to="`/admin/students/${s.id}/progress`">Progress</router-link>
                <button class="pill small danger" @click="removeStudent(s)">Delete</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <form class="row add" @submit.prevent="addStudent(g)">
        <input v-model="newStudent[g.id].nickname" placeholder="Nickname (no real names)" maxlength="60" required>
        <select v-model="newStudent[g.id].avatar"><option v-for="a in avatars" :key="a" :value="a">{{ a }}</option></select>
        <button class="pill primary small" type="submit">+ Add child</button>
      </form>
    </section>

    <form class="row card" @submit.prevent="addGroup">
      <input v-model="newGroup" placeholder="New family or class name" maxlength="120" required>
      <button class="pill primary small" type="submit">+ Add group</button>
    </form>

    <h2>Account</h2>
    <form class="card row" @submit.prevent="saveParentPin">
      <label>Parent PIN (4 digits) — gets you from child mode back to parent mode, and guards settings on the child's iPad
        <input v-model="parentPin" inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="off" required>
      </label>
      <button class="pill primary small" type="submit">{{ session.adult?.has_parent_pin ? 'Change' : 'Set' }} PIN</button>
    </form>

    <div v-if="qr" class="modal" @click.self="qr = null">
      <div class="card sheet">
        <h2 class="zh">{{ qr.student.avatar }} {{ qr.student.nickname }}</h2>
        <img :src="qr.dataUrl" alt="QR code login link" width="300" height="300">
        <p class="muted">Scan with the iPad camera, open in Safari, then <b>Share → Add to Home Screen</b>.
          If the Home Screen app asks who you are, use the join code instead.</p>
        <input :value="qr.url" readonly @focus="$event.target.select()">
        <div class="row"><button class="pill" @click="showQr(qr.student, true)">New QR (revoke old)</button><button class="pill primary" @click="qr = null">Done</button></div>
      </div>
    </div>

    <div v-if="pinFor" class="modal" @click.self="pinFor = null">
      <div class="card sheet">
        <h2 class="zh">{{ pinFor.avatar }} {{ pinFor.nickname }}: choose 4 pictures</h2>
        <PicturePin @done="savePin" />
        <button class="pill" @click="pinFor = null">Cancel</button>
      </div>
    </div>
    <p class="muted small row">App version {{ version }}
      <button class="pill small" title="Reload the newest version of the app on this device" @click="hardReset">Update app</button>
    </p>
  </div>
</template>

<style scoped>
.group { margin-bottom: 16px; display: flex; flex-direction: column; gap: 12px }
.head { gap: 12px }
.who { white-space: nowrap }
.av { font-size: 28px }
.add input { flex: 1 }
.modal { position: fixed; inset: 0; background: #0006; display: grid; place-items: center; padding: 16px; z-index: 10 }
.sheet { max-width: 440px; width: 100%; display: flex; flex-direction: column; gap: 12px; align-items: center; text-align: center }
.sheet input { width: 100% }
</style>
