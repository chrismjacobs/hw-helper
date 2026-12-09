<script setup>
// Read-aloud voice and speed for this iPad (kept on the device: each iPad has different voices).
import { onBeforeUnmount, reactive, ref } from 'vue'
import { canSpeak, deviceVoice, onVoices, qualityLabel, setDeviceVoice, speakWith, voicesFor } from '../lib/voices.js'

const props = defineProps({ enLang: { type: String, default: 'en-GB' } })

const ROWS = [
  { family: 'en', label: 'English voice', lang: () => props.enLang, sample: 'The Barefoot King lives in a palace. barefoot, comfortable.' },
  { family: 'zh', label: '中文 voice 中文語音', lang: () => 'zh-TW', sample: '赤腳國王住在王宮裡。' },
  { family: 'ja', label: '日本語 voice', lang: () => 'ja-JP', sample: 'むかし むかし、はだしの おうさまが いました。' },
]
const lists = ref({ en: [], zh: [], ja: [] })
const choice = reactive(Object.fromEntries(ROWS.map((r) => [r.family, { voice: '', rate: 'normal', ...deviceVoice(r.family) }])))

const off = onVoices(() => {
  lists.value = Object.fromEntries(ROWS.map((r) => [r.family, voicesFor(r.family, r.lang())]))
})
onBeforeUnmount(off)

function save(family) { setDeviceVoice(family, { ...choice[family] }) }
function test(row) {
  window.speechSynthesis.cancel()
  speakWith(row.family, row.sample, { lang: row.lang() })
}
const label = (v) => `${v.name}${qualityLabel(v) && !/enhanced|premium/i.test(v.name) ? ` (${qualityLabel(v)})` : ''} · ${v.lang}`
</script>

<template>
  <fieldset class="vp">
    <legend>Read-aloud on this iPad 朗讀</legend>
    <p v-if="!canSpeak" class="muted">This browser has no read-aloud.</p>
    <template v-else>
      <div v-for="row in ROWS" :key="row.family" class="row vrow">
        <label class="grow">{{ row.label }}
          <select v-model="choice[row.family].voice" @change="save(row.family)">
            <option value="">Automatic: {{ lists[row.family][0]?.name || 'default' }}</option>
            <option v-for="v in lists[row.family]" :key="v.voiceURI" :value="v.voiceURI">{{ label(v) }}</option>
          </select>
        </label>
        <label>Speed
          <select v-model="choice[row.family].rate" @change="save(row.family)">
            <option value="normal">Normal</option>
            <option value="slow">Slow</option>
          </select>
        </label>
        <button class="pill small" type="button" @click="test(row)">▶ Test</button>
      </div>
      <p class="muted note">Robotic voices are left out. For the most natural sound, download a better voice:
        iPad <b>Settings → Accessibility → Spoken Content → Voices</b> → English (or Chinese, Taiwan, or Japanese) → pick one marked
        <b>Enhanced</b> or <b>Premium</b> and tap download, then come back here and choose it. Saved on this iPad straight away.</p>
    </template>
  </fieldset>
</template>

<style scoped>
.vp { border: 2px solid var(--line); border-radius: 14px; padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; background: var(--card); margin-bottom: 14px }
legend { font-weight: 600; padding: 0 6px }
.vrow { align-items: end }
.grow { flex: 1; min-width: 220px }
label { display: flex; flex-direction: column; gap: 4px; font-size: 15px; color: var(--soft) }
select { font: inherit; color: var(--ink); background: var(--field); border: 2px solid var(--line); border-radius: 10px; padding: 8px; min-height: 44px; max-width: 100% }
.note { margin: 0; font-size: 14px }
</style>
