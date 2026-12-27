<script setup>
// Parent controls (CLAUDE.md §7). Used on the admin site and behind the parent PIN on the child's iPad.
import { reactive, watch } from 'vue'

const props = defineProps({ modelValue: { type: Object, required: true } })
const emit = defineEmits(['update:modelValue'])
const s = reactive(JSON.parse(JSON.stringify(props.modelValue)))
watch(s, () => emit('update:modelValue', JSON.parse(JSON.stringify(s))), { deep: true })

// `accent` colours the app itself (buttons, tabs, headings); the rest colour the writing squares.
const PRESETS = {
  'Workbook (default)': { accent: '#2f7d5a', stroke: '#e8770e', outline: '#d9d3c4', drawing: '#2f7d5a', paper: '#fffdf6', highlight: '#ff9a1f', theme: 'light' },
  'Ocean': { accent: '#1f6fb2', stroke: '#1f6fb2', outline: '#cfdbe6', drawing: '#0d4f8b', paper: '#f7fbff', highlight: '#36a3ff', theme: 'light' },
  'Berry': { accent: '#9b2f6e', stroke: '#b0306a', outline: '#e3d0da', drawing: '#5a2a82', paper: '#fffafc', highlight: '#ff5fa2', theme: 'light' },
  'Night': { accent: '#2f7d5a', stroke: '#ffb347', outline: '#4b5d54', drawing: '#7ee0ae', paper: '#1d2b24', highlight: '#ffd166', theme: 'dark' },
  'High contrast': { accent: '#000000', stroke: '#000000', outline: '#bdbdbd', drawing: '#0047ff', paper: '#ffffff', highlight: '#ff6a00', theme: 'light' },
}
const colorKeys = [['accent', 'App colour'], ['stroke', 'Stroke animation'], ['outline', 'Outline (trace)'], ['drawing', 'Pencil ink'], ['paper', 'Paper'], ['highlight', 'Hint highlight']]
if (!s.colors.accent) s.colors.accent = '#2f7d5a'
s.spelling = { case: 'fix', feedback: 'each', spare: 0, voice: 'en-GB', show_meaning: true, ...(s.spelling || {}) }
s.reward_game = { every: 3, seconds: 90, ...(s.reward_game || {}) }
s.reward_game.prices = { bomb: 50, shield: 60, time: 80, ...(s.reward_game.prices || {}) }
</script>

<template>
  <div class="sf">
    <fieldset>
      <legend>Colours 顏色</legend>
      <div class="row">
        <button v-for="(c, name) in PRESETS" :key="name" class="pill small" type="button" @click="Object.assign(s.colors, c)">
          <span class="sw" :style="{ background: c.paper, borderColor: c.accent }"><i :style="{ background: c.stroke }"></i></span>{{ name }}
        </button>
      </div>
      <div class="colors">
        <label v-for="[k, label] in colorKeys" :key="k">{{ label }} <input v-model="s.colors[k]" type="color"></label>
        <label>Theme
          <select v-model="s.colors.theme"><option value="light">Light</option><option value="dark">Dark</option></select>
        </label>
      </div>
    </fieldset>

    <fieldset>
      <legend>Accuracy 準確度</legend>
      <label>Strictness
        <select v-model="s.strictness">
          <option value="gentle">Gentle — accepts wobbly strokes</option>
          <option value="normal">Normal</option>
          <option value="test">Test — strict, like a real test</option>
        </select>
      </label>
      <label>Words (詞語)
        <select v-model="s.word_strictness">
          <option value="char">Keep good characters: Again redoes only the ones with slips</option>
          <option value="word">Whole word in one go: Again redoes every character</option>
        </select>
      </label>
      <label>Show a hint after this many misses on one stroke (0 = never). Also applies in test mode.
        <input v-model.number="s.hint_after_misses" type="number" min="0" max="10">
      </label>
      <label>3 stars: at most this many slips per character in 寫
        <input v-model.number="s.stars.three" type="number" min="0" max="20">
      </label>
      <label>2 stars: at most this many slips per character in 寫
        <input v-model.number="s.stars.two_max_slips_per_char" type="number" min="0" max="20">
      </label>
    </fieldset>

    <fieldset>
      <legend>Layout 版面</legend>
      <label>Writing hand (landscape iPad)
        <select v-model="s.handedness">
          <option value="right">Right-handed: writing boxes on the left</option>
          <option value="left">Left-handed: writing boxes on the right</option>
        </select>
      </label>
    </fieldset>

    <fieldset>
      <legend>Test mode 測驗</legend>
      <label class="check"><input v-model="s.test_only" type="checkbox"> <span><b>Pure test:</b> only 寫 from memory. 看 Watch, 描 Trace and the faint outline are turned off. The stroke hint (below, under Accuracy) still flashes after the set number of misses, so your child can't get stuck; set it to 0 for no help at all.</span></label>
      <label>📝 測驗 Test screen: how often a Bubble Blaster game comes (correct = 3 stars, at the first try or after Again). Each set gives the game in its first 3 tests of 單字, of 詞語 (or of English spelling); those 3 go Gentle → Normal → Strict for Chinese strokes.
        <select v-model.number="s.reward_game.every">
          <option :value="0">No game</option>
          <option v-for="n in [2, 3, 4, 5, 6]" :key="n" :value="n">After every {{ n }} correct answers</option>
          <option v-if="![0, 2, 3, 4, 5, 6].includes(s.reward_game.every)" :value="s.reward_game.every">After every {{ s.reward_game.every }} correct answers</option>
        </select>
      </label>
      <label>Game length in seconds
        <input v-model.number="s.reward_game.seconds" type="number" min="30" max="600" step="15" :disabled="!s.reward_game.every">
      </label>
      <p class="muted">🛒 Shop prices in Homework Quest rings. Your child buys these on the Test start screen (one of each, kept until used) and taps them during the game.</p>
      <label>💣 Bomb (pops every bubble)
        <input v-model.number="s.reward_game.prices.bomb" type="number" min="1" max="10000" :disabled="!s.reward_game.every">
      </label>
      <label>🛡 Force field (7 seconds)
        <input v-model.number="s.reward_game.prices.shield" type="number" min="1" max="10000" :disabled="!s.reward_game.every">
      </label>
      <label>⏱ +30 seconds of game time
        <input v-model.number="s.reward_game.prices.time" type="number" min="1" max="10000" :disabled="!s.reward_game.every">
      </label>
    </fieldset>

    <fieldset>
      <legend>English spelling 英文拼字</legend>
      <label>Wrong capital or small letter (e.g. B for b)
        <select v-model="s.spelling.case">
          <option value="fix">Fix it gently: the box turns amber and shows the right letter, no slip</option>
          <option value="count">Count it as a slip</option>
        </select>
      </label>
      <label>When to check the letters
        <select v-model="s.spelling.feedback">
          <option value="each">Each letter as it is written (practice)</option>
          <option value="end">All at once on Done, like a test</option>
        </select>
      </label>
      <label :class="{ off: s.spelling.feedback !== 'end' }">Extra empty boxes, so the number of boxes doesn't give the word's length away (only with "on Done")
        <select v-model.number="s.spelling.spare" :disabled="s.spelling.feedback !== 'end'">
          <option :value="0">None</option><option :value="1">1</option><option :value="2">2</option><option :value="3">3</option>
        </select>
      </label>
      <label>Read-aloud voice
        <select v-model="s.spelling.voice">
          <option value="en-GB">British English</option>
          <option value="en-US">American English</option>
        </select>
      </label>
      <label class="check"><input v-model="s.spelling.show_meaning" type="checkbox"> Show the Chinese meaning while spelling</label>
      <p class="muted note">The hint setting above (misses before a hint) also applies per letter: the letter then shows faintly. Pure test mode hides 抄 Copy.</p>
    </fieldset>

    <fieldset>
      <legend>寫 mode and other</legend>
      <label class="check"><input v-model="s.write_mode.show_meaning" type="checkbox"> Show the English meaning in 寫 mode</label>
      <label class="check" :class="{ off: s.test_only }"><input v-model="s.write_mode.faint_outline" type="checkbox" :disabled="s.test_only"> Show a very faint outline in 寫 mode</label>
      <label class="check" :class="{ off: s.test_only }"><input v-model="s.unlock_write_after_trace" type="checkbox" :disabled="s.test_only"> Unlock 寫 only after 描 is done</label>
      <label class="check"><input v-model="s.sound" type="checkbox"> Sounds</label>
    </fieldset>
  </div>
</template>

<style scoped>
.sf { display: flex; flex-direction: column; gap: 14px }
fieldset { border: 2px solid var(--line); border-radius: 14px; padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; background: var(--card) }
legend { font-weight: 600; padding: 0 6px }
label { display: flex; flex-direction: column; gap: 4px; font-size: 15px; color: var(--soft) }
label.check { flex-direction: row; align-items: center; gap: 10px; color: var(--ink); min-height: 44px }
label.check input { width: 24px; height: 24px; flex: none }
.off { opacity: .5 }
.note { margin: 0; font-size: 14px }
.colors { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px }
input[type=color] { width: 100%; height: 44px; border: 2px solid var(--line); border-radius: 10px; padding: 2px; background: var(--field) }
select, input[type=number] { font: inherit; color: var(--ink); background: var(--field); border: 2px solid var(--line); border-radius: 10px; padding: 8px; min-height: 44px }
.sw { display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 6px; border: 3px solid }
.sw i { width: 8px; height: 8px; border-radius: 50% }
</style>
