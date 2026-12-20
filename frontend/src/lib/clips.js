// Recorded read-aloud clips (ElevenLabs, made by `flask audio`; see docs/decisions.md).
// clipTexts(set) lists every text a screen passes to speakWith() for that set, so the generator
// (scripts/audio_texts.mjs) records exactly those. A text without a clip falls back to the iPad voice.
import { tokens } from './english.js'
import { kanaText, markSegments, spokenAt } from './japanese.js'
import { clipKey, preloadWords } from './voices.js'

const SPEAKABLE = /[\p{L}\p{N}]/u // skip pieces that are only punctuation or spaces

// [{ text, kind: 'word' | 'para' }] for one set, de-duplicated by clipKey.
export function clipTexts(set) {
  const lang = set.lang || 'zh'
  const items = set.items || []
  const paras = set.reading?.paragraphs || []
  const out = []
  const add = (text, kind) => { if (text && SPEAKABLE.test(text)) out.push({ text, kind }) }
  if (lang === 'zh') {
    items.forEach((it) => it.words?.forEach((w) => add(w.word, 'word'))) // 詞語: 聽音寫詞語 and 🔊
    paras.forEach((p) => add(p.text, 'para')) // 課文: 讀給我聽, paragraph by paragraph
  } else if (lang === 'en') {
    items.forEach((it) => add(it.char, 'word')) // spelling words
    paras.forEach((p) => {
      add(p.text, 'para')
      tokens(p.text).forEach((tk) => tk.word && add(tk.t, 'word')) // tap any word in the story
    })
  } else if (lang === 'ja') {
    items.forEach((it) => add(it.zhuyin || it.char, 'word')) // かく and よむ say the kana reading
    paras.forEach((p) => {
      add(kanaText(p.text), 'para')
      markSegments(p.text, items).forEach((s, i, segs) => add(spokenAt(segs, i), 'word')) // tap a phrase
    })
  }
  const seen = new Set()
  return out
    .map((x) => ({ ...x, text: clipKey(lang, x.text) }))
    .filter((x) => !seen.has(x.text) && seen.add(x.text))
}

// Decode a set's practice words ahead of time (the 🔊 buttons), so the first tap plays at once.
// Only the item words: every word of a story would take a lot of memory once decoded.
export function preloadSetWords(set) {
  if (!set) return
  const lang = set.lang || 'zh'
  const items = set.items || []
  const texts = lang === 'zh' ? items.flatMap((it) => (it.words || []).map((w) => w.word))
    : lang === 'ja' ? items.map((it) => it.zhuyin || it.char)
      : items.map((it) => it.char)
  preloadWords(lang, texts.filter(Boolean))
}
