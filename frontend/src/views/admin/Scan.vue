<script setup>
// Photo of a worksheet → S3 → Claude extraction → review in the set editor (always human-confirmed).
import { onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, get } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'

const router = useRouter()
const status = ref('')
const error = ref('')
const preview = ref('')
let timer = null

// Downscale on the device: keeps uploads small and under the 5 MB image limit.
function downscale(file, max = 2000) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height))
      const c = document.createElement('canvas')
      c.width = Math.round(img.width * k)
      c.height = Math.round(img.height * k)
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
      c.toBlob((b) => (b ? resolve(b) : reject(new Error('Could not read image'))), 'image/jpeg', 0.85)
      URL.revokeObjectURL(img.src)
    }
    img.onerror = () => reject(new Error('Could not read that image.'))
    img.src = URL.createObjectURL(file)
  })
}

async function upload(e) {
  const file = e.target.files?.[0]
  if (!file) return
  error.value = ''
  try {
    status.value = 'Preparing photo…'
    const blob = await downscale(file)
    preview.value = URL.createObjectURL(blob)
    const fd = new FormData()
    fd.append('file', blob, 'worksheet.jpg')
    status.value = 'Uploading…'
    const { scan } = await api('/scans', { method: 'POST', body: fd })
    status.value = 'Reading the worksheet with Claude… (usually under a minute)'
    poll(scan.id)
  } catch (err) {
    status.value = ''
    error.value = err.message
  }
}

function poll(id) {
  timer = setTimeout(async () => {
    try {
      const { scan } = await get(`/scans/${id}`)
      if (scan.status === 'ready') router.push({ path: '/admin/sets/new', query: { fromScan: id } })
      else if (scan.status === 'error') { status.value = ''; error.value = scan.extracted?.error || 'Extraction failed.' }
      else poll(id)
    } catch (err) { status.value = ''; error.value = err.message }
  }, 2500)
}

onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Scan a worksheet 掃描作業</h1>
    <div class="card" style="display:flex;flex-direction:column;gap:12px">
      <p>Take a clear, flat photo of the 生字 worksheet. The characters and words are read automatically,
        then shown in the set editor for you to check and fix before anything is saved.</p>
      <label class="pill primary" style="align-self:flex-start">📷 Choose or take photo
        <input type="file" accept="image/*" capture="environment" hidden @change="upload">
      </label>
      <p v-if="status" class="badge">{{ status }}</p>
      <p v-if="error" class="error">{{ error }}</p>
      <img v-if="preview" :src="preview" alt="Worksheet preview" style="max-width:100%;max-height:420px;border-radius:12px">
    </div>
  </div>
</template>
