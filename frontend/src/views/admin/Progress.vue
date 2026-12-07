<script setup>
import { computed, onMounted, ref } from 'vue'
import { get } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'

const props = defineProps({ id: { type: String, required: true } })
const data = ref(null)
const filter = ref('all')

onMounted(async () => { data.value = await get(`/progress?student_id=${props.id}`) })

const rows = computed(() => (data.value?.entries || []).filter((e) => filter.value === 'all' || e.type === filter.value))
const stars = (n) => '★'.repeat(n) + '☆'.repeat(3 - n)
</script>

<template>
  <div class="admin">
    <AdminNav />
    <template v-if="data">
      <h1 class="zh">{{ data.student.avatar }} {{ data.student.nickname }} — Progress 進度</h1>
      <div class="row">
        <span class="badge ok">⭐ {{ data.summary.stars }} / {{ data.summary.max_stars }} (from memory)</span>
        <span class="badge">Mastered {{ data.summary.mastered }} / {{ data.summary.targets }}</span>
        <span class="badge">Not started {{ data.summary.not_started }}</span>
        <select v-model="filter"><option value="all">Characters and words</option><option value="item">Characters only</option><option value="word">Words only</option></select>
      </div>
      <p class="muted">Weakest first: fewest stars from memory (寫), then most slips. Stars sync when the iPad is online.</p>
      <table>
        <thead><tr><th>Target</th><th>Zhuyin</th><th>Set</th><th>寫 best</th><th>描</th><th>Avg slips (寫)</th><th>Attempts</th><th>Last</th></tr></thead>
        <tbody>
          <tr v-for="e in rows" :key="e.type + e.id">
            <td class="zh big">{{ e.label }}</td>
            <td class="zh">{{ e.zhuyin }}</td>
            <td class="zh">{{ e.set }}</td>
            <td class="stars">{{ stars(e.best_write) }}</td>
            <td>{{ e.best_trace ? '✓' : '' }}</td>
            <td>{{ e.avg_write_mistakes ?? '—' }}</td>
            <td>{{ e.attempts }}</td>
            <td class="muted">{{ e.last ? new Date(e.last).toLocaleDateString() : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </div>
</template>

<style scoped>
.big { font-size: 24px }
.stars { color: var(--star); letter-spacing: 2px }
</style>
