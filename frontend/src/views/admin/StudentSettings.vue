<script setup>
import { onMounted, ref } from 'vue'
import { get, put } from '../../api.js'
import AdminNav from '../../components/AdminNav.vue'
import SettingsForm from '../../components/SettingsForm.vue'

const props = defineProps({ id: { type: String, required: true } })
const settings = ref(null)
const formKey = ref(0) // re-create the form only when settings come from the server
const msg = ref('')
const error = ref('')

onMounted(async () => { settings.value = (await get(`/students/${props.id}/settings`)).settings })

async function save() {
  error.value = ''
  try {
    settings.value = (await put(`/students/${props.id}/settings`, settings.value)).settings
    formKey.value += 1
    msg.value = 'Saved. The iPad picks this up at its next sync.'
  } catch (e) { error.value = e.message }
}
</script>

<template>
  <div class="admin">
    <AdminNav />
    <h1>Settings 設定</h1>
    <template v-if="settings">
      <SettingsForm :key="formKey" v-model="settings" />
      <div class="row" style="margin-top:14px">
        <button class="pill primary" @click="save">Save</button>
        <router-link to="/admin" class="pill">Back</router-link>
        <span v-if="msg" class="badge ok">{{ msg }}</span>
        <span v-if="error" class="error">{{ error }}</span>
      </div>
    </template>
  </div>
</template>
