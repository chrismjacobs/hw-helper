<script setup>
// An address this version of the app doesn't know. Usually it means a newer version has pages this
// saved copy hasn't got yet (e.g. right after a deploy), so look for an update first: when it takes
// over, the page reloads at this same address. Only if there is none, say "not found".
import { onMounted, ref } from 'vue'
import { checkForUpdate, hardReset } from '../lib/update.js'

const state = ref('checking') // checking | updating | missing

onMounted(async () => {
  if (await checkForUpdate()) {
    state.value = 'updating'
    setTimeout(() => { state.value = 'missing' }, 15000) // the reload should have happened by now
  } else {
    state.value = 'missing'
  }
})
</script>

<template>
  <main class="admin" style="text-align: center; padding-top: 18vh">
    <template v-if="state !== 'missing'">
      <h1>Updating… 更新中</h1>
      <p class="muted">Getting the newest version of the app.</p>
    </template>
    <template v-else>
      <h1>Page not found 找不到這一頁</h1>
      <p class="muted">If this page is new, the app on this device may be out of date.</p>
      <p class="row" style="justify-content: center">
        <router-link class="pill" to="/">Home</router-link>
        <button class="pill" @click="hardReset">Update app</button>
      </p>
    </template>
  </main>
</template>
