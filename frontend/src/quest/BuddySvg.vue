<script setup>
// The study buddy (focusMode.MD A.7): one 200×200 SVG, poses as variants of the same shapes.
// Poses: working | waiting | determined | cheering | allDone
import { computed } from 'vue'
import { mix } from '../lib/util.js'

const props = defineProps({
  pose: { type: String, default: 'working' },
  color: { type: String, default: '#4DA3FF' },
  size: { type: Number, default: 220 },
})
const INK = '#0A0E14'
// Waiting: about 25% darker and less saturated (#4DA3FF -> about #3A6596).
const body = computed(() => (props.pose === 'waiting' ? mix(props.color, '#1A2330', 0.45) : props.color))
const happy = computed(() => props.pose === 'cheering' || props.pose === 'allDone')
const writing = computed(() => props.pose === 'working' || props.pose === 'determined')
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 200 200" aria-hidden="true">
    <!-- desk -->
    <rect x="0" y="150" width="200" height="10" rx="5" fill="#2A3646" />

    <!-- arms up go behind the body -->
    <g v-if="happy">
      <line x1="52" y1="96" x2="26" y2="52" :stroke="body" stroke-width="12" stroke-linecap="round" />
      <line x1="148" y1="96" x2="174" y2="52" :stroke="body" stroke-width="12" stroke-linecap="round" />
    </g>

    <!-- thought bubble while waiting -->
    <g v-if="pose === 'waiting'">
      <circle cx="150" cy="40" r="20" fill="#2A3646" /><circle cx="128" cy="66" r="7" fill="#2A3646" />
      <circle cx="140" cy="40" r="3.5" fill="#C9D4E2" /><circle cx="150" cy="40" r="3.5" fill="#C9D4E2" />
      <circle cx="160" cy="40" r="3.5" fill="#C9D4E2" />
    </g>

    <!-- gold star above the head when everything is done -->
    <path v-if="pose === 'allDone'" d="M100 4l6.5 13.4 14.8 1.8-11 10.3 2.9 14.6L100 37l-13.2 7.1 2.9-14.6-11-10.3 14.8-1.8z"
          fill="#F5C451" />

    <!-- body -->
    <ellipse cx="100" cy="108" rx="56" ry="50" :fill="body" />
    <ellipse v-if="pose !== 'waiting'" cx="100" cy="125" rx="30" ry="20" fill="#FFF" opacity=".18" />

    <!-- face -->
    <g v-if="happy">
      <path d="M70 100 Q80 88 90 100" :stroke="INK" stroke-width="4" fill="none" stroke-linecap="round" />
      <path d="M110 100 Q120 88 130 100" :stroke="INK" stroke-width="4" fill="none" stroke-linecap="round" />
      <path d="M84 118 Q100 134 116 118" :stroke="INK" stroke-width="4" fill="none" stroke-linecap="round" />
    </g>
    <g v-else>
      <circle cx="80" cy="98" r="10" fill="#FFF" /><circle cx="120" cy="98" r="10" fill="#FFF" />
      <!-- gaze: down = working, up = waiting -->
      <circle cx="82" :cy="pose === 'waiting' ? 93 : 102" r="4.5" :fill="INK" />
      <circle cx="122" :cy="pose === 'waiting' ? 93 : 102" r="4.5" :fill="INK" />
      <line v-if="pose === 'waiting'" x1="84" y1="128" x2="116" y2="128" :stroke="INK" stroke-width="3" stroke-linecap="round" />
      <g v-if="pose === 'determined'">
        <line x1="68" y1="82" x2="90" y2="87" :stroke="INK" stroke-width="3.5" stroke-linecap="round" />
        <line x1="132" y1="82" x2="110" y2="87" :stroke="INK" stroke-width="3.5" stroke-linecap="round" />
      </g>
    </g>

    <!-- paper and pencil -->
    <g v-if="writing">
      <rect x="58" y="140" width="84" height="12" rx="2" fill="#E8EEF5" />
      <line x1="66" y1="146" x2="104" y2="146" stroke="#9AA7B8" stroke-width="2" />
      <line x1="128" y1="146" x2="148" y2="118" stroke="#F5C451" stroke-width="7" stroke-linecap="round" />
      <circle cx="148" cy="126" r="8" :fill="body" />
    </g>
    <g v-else-if="pose === 'waiting'">
      <rect x="58" y="140" width="84" height="12" rx="2" fill="#C9D4E2" />
      <line x1="150" y1="147" x2="186" y2="147" stroke="#F5C451" stroke-width="7" stroke-linecap="round" />
    </g>
  </svg>
</template>
