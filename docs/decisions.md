# Design decisions

Newest last. See CLAUDE.md for the original brief.

## 2026-12-07 — first build

- **Flask-SQLAlchemy + Flask-Migrate** wrap SQLAlchemy 2.x and Alembic. JSON columns are `JSON` with a
  `JSONB` variant on Postgres; attempt ids use the portable `Uuid` type. Local dev and tests run on
  SQLite (`DATABASE_URL` empty or unset); production uses Neon Postgres via psycopg 3.
- **Local dev database.** Use `DATABASE_URL=sqlite` for the local SQLite file. An empty value is not
  safe: PowerShell's `$env:DATABASE_URL=""` deletes the variable, so `.env`'s Neon URL loads (this
  happened once during the first build; the app's tables were created in the `neondb` that `.env`
  then pointed to, which turned out to be the wrong address).
- **Diff-applied set edits.** `PUT /api/sets/<id>` takes the whole nested set but updates rows by id,
  creates rows without an id and deletes missing ones, so item/word ids (which attempts reference)
  stay stable. The same code path serves the editor, the seed loader and the scan review.
- **Stroke data in the bundle.** `GET /api/bundle` embeds stroke JSON for every character used by the
  student's decks (~150 KB for the two seed sets), with `char_overrides.data` taking precedence over
  `hanzi-writer-data`. Flask reads the files from `frontend/node_modules/hanzi-writer-data`
  (`STROKE_DATA_DIR`); `/api/strokes/<char>` serves single characters to adults. No CDN at runtime.
- **Bundle ETag** = hash of the content + hash of the best-stars map. `If-None-Match` → 304.
- **Attempt sync** is idempotent: the client UUID is the primary key; the server inserts unknown ids
  and reports every valid id as accepted so the outbox can be cleared. Invalid rows are dropped
  client-side so they never block the queue.
- **Stars.** Trace = 1 star. 寫 = 3 if slips ≤ `stars.three × chars`, 2 if ≤
  `stars.two_max_slips_per_char × chars`, else 1 (matches the prototype at default settings).
  Watch completions are recorded with 0 stars (counted as practice in the progress view).
- **Parent PIN hash format** is PBKDF2-SHA256 (`pbkdf2_sha256$iters$salt$hash`) instead of werkzeug's
  scrypt, so the iPad can verify it offline with WebCrypto. A 4-digit PIN is a child lock, not
  security. On-device settings changes are queued and re-checked by the server with the PIN.
- **Student picture PIN**: 4 taps on a 3×3 picture keypad, stored as a werkzeug hash of `"a-b-c-d"`.
- **Shared iPad / switching child** clears the local bundle; the app warns if unsynced results exist.
- **Scans** are processed in a background thread (fine on one Render instance) with
  `claude-opus-5-5`, structured JSON output and server-side refusal fallback. The result only
  pre-fills the set editor; nothing is saved until an adult presses Save. Photos are downscaled in
  the browser to ≤2000 px JPEG before upload. If `S3_BUCKET` is unset the image is not stored.
- **Slides view** (§11, format TBC) is a data-driven HTML deck: title slide + one slide per main
  character (large 田字格 with zhuyin to the right, words in small 田字格 with zhuyin, English glosses,
  practice row of 2 grey trace + 3 empty). Arrow keys/swipe on screen; Print → PDF one slide per page.
  A `.pptx` export can be added later from the same `GET /api/decks/<id>` data.
- **Taiwan stroke notices** for 隨 (阝), 著 (艹) and 成 are created by `flask seed`. Adults can flag
  more characters (and optionally paste corrected stroke JSON) on the Stroke notes page.
- **Adult accounts** are created with `flask create-adult`; self-registration exists only when
  `INVITE_CODE` is set.

## 2026-12-07 — left-handed layout

- New setting `handedness` (`right` default | `left`). In landscape, `left` mirrors the practice
  screen (writing boxes on the right, coach panel on the left) so a left-handed child's hand does
  not cover the coach panel. Portrait is unchanged (boxes above the coach panel). Parents set it on
  the parent site or behind the parent PIN on the iPad.

## 2026-12-07 — test mode

- New setting `test_only` (default off). When on, practice offers only 寫 (shown as 測驗 寫) and
  starts there; 看 and 描 are hidden, and the faint outline is forced off (the parent form greys it
  out). Stroke hints still follow `hint_after_misses` (owner's request: a child must not get stuck on
  one stroke; slips still count against the stars). Set it to 0 for no help at all.
  `unlock_write_after_trace` is ignored so 寫 can never be locked. Strictness stays separate: pair test mode with "Test" strictness for exam
  conditions.

## 2026-12-07 — app colour and updates on iPad

- New colour setting `colors.accent` ("App colour"). Colour presets set it, so the whole interface
  (buttons, tabs, headings, borders, a tinted background) follows the preset, not just the writing
  squares. The default green keeps the stylesheet's hand-tuned palette; other accents derive the
  palette in `App.vue` for light and dark themes.
- Text fields use `--field`, not `--paper` (the 田字格 colour, which may stay light in dark mode).
- A Home Screen app is resumed rather than reloaded, so it now checks for a new version when it comes
  back to the foreground and every 30 minutes. The parent screen shows "App version" (build time) to
  confirm what a device is running.

## 2026-12-07 — meaning suggestions

- **CC-CEDICT first, OpenAI fallback.** `POST /api/meaning {text, char?, zhuyin?}` looks the character
  or word up in a trimmed CC-CEDICT (`app/data/cedict.tsv.gz`, ~2.5 MB, built by
  `scripts/build_cedict.py`; glosses cut to 1–2 everyday senses). The zhuyin picks the entry for
  polyphones (著 ㄓㄠˊ vs ㄓㄨˋ). Only if the dictionary has nothing and `OPENAI_API_KEY` is set does it
  ask OpenAI (`OPENAI_MODEL`, default `gpt-4o-mini`). The owner chose OpenAI for this; worksheet scans
  still use the Claude API (`ANTHROPIC_API_KEY`). 33 of the 36 seed words are in CC-CEDICT.
- **Licence:** CC BY-SA 4.0. The set editor shows the credit line; `app/data/README.md` records the
  changes. Share-alike applies to the dictionary file, not the app code or users' sets.
- **Editor refresh rule:** when a character or word changes, zhuyin is always re-suggested; the
  meaning is filled if empty or still the previous suggestion, so a meaning typed by hand is kept.
  Opening an existing set changes nothing.

## 2026-12-08 — 第九課 set and 課文 (lesson text) exercises

- **New seed set "第九課 赤腳國王"** (unit 9): the 18 生字 from the textbook page, with the words the
  lesson text highlights. Where only a single character is highlighted, it is extended to the
  surrounding words, as the teacher circles them (熱 → 又熱又燙, 更 → 更快樂, 壞 → 壞了). Readings follow
  the textbook (一定 ㄧˊ, 暖和 ˙ㄏㄨㄛ, 舒服 ㄈㄨˊ). All editable in the set editor. The old 第二單元 /
  新單元 sets are kept.
- **`sets.reading` (JSON, nullable):** `{title, author, paragraphs: [{text, zhuyin: [one per char]}]}`.
  Zhuyin is suggested by pypinyin and corrected by the adult per character (set editor → 課文 →
  Check zhuyin). pypinyin 0.55 does not apply 一/不 tone changes, so those are fixed by hand.
- **Copyright:** lesson texts belong to the publisher. They are never committed: the 第九課 text
  lives in `seed/private/readings.json` (git-ignored, loaded by `flask seed` into sets with the same
  title) or is entered in the set editor. `text_book/` scans are git-ignored too.
- **Student 課文 screen** (`/reading/<set_id>`, 📖 on the home card):
  - 讀 Read: vertical text like the book, zhuyin on/off, text size, 生字 words in blue; tap a 生字
    to practise it; read-aloud with the iPad's zh-TW voice (no score).
  - 排 Order: tap a paragraph's sentences in order (clauses split at ，。！？：；, very short ones
    joined), or the whole story's paragraphs in order. Stars: no wrong taps 3, up to a third of the
    pieces 2, else 1. Builds the memory of the story that exam questions rely on.
  - 填 Fill: every occurrence of a 生字 in a paragraph is a blank showing only its zhuyin; the child
    writes each from memory in a 田字格. Stars use the 寫 rules for the number of blanks.
- **Attempts:** `target_type` `para` (target_id = set_id × 100 + paragraph index) with modes
  `order` / `gap`, and `story` (target_id = set_id) with mode `order`. Paragraph scores are keyed by
  position, so reordering paragraphs in the editor moves their history. Progress shows them in a
  separate 課文 section; the 生字 summary is unchanged.

## 2026-12-09 — English spelling sets

- **Separate sets, `sets.lang = 'en'`** (default `'zh'`), fixed at creation. An English set's items
  are spelling words: `set_items.char` (widened to 32) holds the word, `meaning` a Chinese gloss, no
  zhuyin, no 詞語. Its story is `sets.reading` with `paragraphs: [{text}]` (spaces kept, no zhuyin).
  Kept in one table so decks, the bundle, attempts and progress work unchanged.
- **Writing English: Scribble, one box per letter.** Tried on the iPad with a trial page: with one
  letter per box Scribble has no word to guess, so it cannot autocorrect a misspelling. Boxes use
  `inputmode="none"` and autocorrect/autocapitalize/spellcheck off. Two letters landing in one box
  spill into the next.
- **Judging a letter:** letters that differ only in size (c o s v w x z k p u) accept either case;
  l/I/1/| and o/0 are look-alikes; full-width letters are normalised. A wrong case elsewhere is set by
  the parent: `fix` (box turns amber with the right letter, no slip; the child sees it without a red
  mark) or `count` (a slip).
- **Settings `spelling`:** `case` fix|count, `feedback` each (check per letter, wrong letters shake and
  clear) | end (check on Done, like a test), `spare` 0–3 extra boxes with `end` so the length is not
  given away, `voice` en-GB|en-US, `show_meaning`. `hint_after_misses` applies per letter (the letter
  shows faintly). Test mode hides 抄 Copy.
- **Student screens:** `/spell/<set>`: 抄 Copy (word shown faintly, 1 star, stored as mode `trace`) and
  拼 Spell (hear it, write it, mode `spell`; stars: no slips 3, up to a third of the letters 2, else
  1). `/story/<set>`: Read (tap any word to hear it, spelling words in blue), Order (sentences split at
  . ! ?, or the paragraphs), Fill (the first occurrence of each spelling word per paragraph is a
  blank, heard then spelled). Story targets/modes are the same as 課文 (`para`/`story`, `order`/`gap`).
  Spelling words match simple forms (steps, stepped, carpets) but only whole words ("so" ≠ "also").
- **Progress:** `spell` counts as "from memory" alongside 寫; English rows show the Chinese meaning.
  Slides skip English sets for now.
- **Unit 9 English story:** a retelling of 赤腳國王 with one English spelling word per 生字 (9 core,
  9 challenge). "Follow-me carpets" for 隨身地毯; it ends by saying they are shoes, which the Chinese
  leaves for the reader to infer. Adapted from the publisher's text, so it lives in
  `seed/private/english.json` (git-ignored) and `flask seed` loads it into a deck "English spelling".
- **Read-aloud voices (2026-12-09):** the first voice iPadOS lists for a language is often a robotic
  Eloquence voice (Eddy, Rocko, Flo…) or a novelty one, which sounded bad. `lib/voices.js` now leaves
  those out and ranks the rest: the chosen accent first (en-GB / en-US; zh-TW for Chinese, never
  Cantonese zh-HK), then Premium > Enhanced > standard. Parents can pick a voice and Normal/Slow speed
  per language on the iPad's parent screen, with a Test button. That choice is stored on the device,
  not in the synced settings, because each iPad has different voices installed.

## 2026-12-09 — Japanese: stroke data trial

- **Stroke data: AnimCJK** (github.com/parsimonhi/animCJK, pinned commit), not hanzi-writer-data,
  which has no kana and uses Chinese forms. Its graphics files are in the same format as Make Me a
  Hanzi, so Hanzi Writer uses them directly. Licence: Arphic Public License (kana also LGPL).
  `scripts/build_strokes_ja.py` downloads it and writes `data/strokes-ja/<char>.json` (git-ignored,
  run in the Render build step). Served by `/api/strokes/<char>?lang=ja`; it never falls back to the
  Chinese data, because the same code point can have a different stroke order (王 田 馬).
- **Looped kana:** AnimCJK splits a self-crossing stroke (あ ぬ の め は …) into outline pieces with
  the same median tail. The build joins them, so あ is 3 strokes, not 4.
- **"Already known from Chinese":** each kanji gets `tw` from comparing it with AnimCJK's Taiwan
  (ZhHant) stroke data: same / order / count / shape / new. Grades 1–2 (240 kanji): 171 same,
  21 order (王 田 生 右 馬 書 北…), 9 count (艹 and 辶 are 3 strokes in Japan), 5 shape, 34 new
  (国 学 気…). Plan: "same" kanji go straight to 寫 and practise the reading; "order" ones get a
  notice and start with 看.
- **Trial page `/ja-test`** (no login): Watch/Trace/Write for test kana and kanji at each strictness,
  with a "fair / too strict / too lenient" log to copy. Japanese sets wait for this trial.
- **Draft story** `seed/private/japanese.json` (not loaded yet): はだしの王さま, mostly hiragana with
  分かち書き spaces, furigana written as 漢字{よみ}. Kanji to write: 日 石 足 大 人 小 下 (same as
  Chinese), 王 馬 (order differs); 国 is read only; kana words はだし じゅうたん みち あつい くつ.
- AnimCJK's Taiwan data could later replace the hand notes for 隨 and 著 in Chinese practice.

## 2026-12-09 — Japanese sets

- **`lang='ja'` sets** (no migration: `sets.lang` and the wider `set_items.char` already allow it).
  An item is one kanji (王), kanji word (馬車) or kana word (はだし) in `char`, its kana reading in
  `zhuyin` (required when there is a kanji, kana only), a Chinese/English gloss in `meaning`, no 詞語.
- **Story:** `{title, author, paragraphs: [{text}]}` with furigana written into the text as
  `漢字{よみ}` (adult-friendly to type; the server rejects stray braces and non-kana readings).
  Shown vertically with HTML `<ruby>` (furigana to the right in vertical-rl), as text nodes only.
  Read-aloud speaks the kana version, since the iPad voice misreads kanji. 分かち書き spaces are kept.
- **Bundle:** Japanese sets' characters get `strokes_ja` (AnimCJK), separate from `strokes`, so the
  same code point can't pick up the Chinese stroke order.
- **Student screen `/japanese/<set>`:** おはなし Story (tap a word or a paragraph number to hear it,
  ふりがな on/off), かく Write (看/描/寫 per item as for 生字; the 寫 cue is the kana reading for kanji,
  or 🔊 + meaning for kana words; badges per kanji: 你會寫 / 筆順不同 / …; the opening tip says to go
  straight to 寫 when every kanji is already known, or to watch first when Japan's order differs), and
  よむ Read (pick the reading of each kanji from 3; 3 stars first try, 2 after one miss, else 1;
  attempt mode `read`). Home counts write + read stars. No story exercises (order/fill) yet.
- Voice picker has a 日本語 row (Kyoko / Otoya ranked first). Slides stay 生字-only.

## 2026-12-10 — Recorded read-aloud (ElevenLabs)

- The iPad voices were too poor for Japanese and English, so read-aloud texts are recorded ahead of
  time with ElevenLabs (`eleven_multilingual_v2`, MP3 64 kbps). Generated from Claude Code with
  `flask audio make <set ids>|--all` (no admin screen: scans and other admin extras are unused).
- **Which texts:** exactly what the screens pass to `speakWith()`, listed by `clipTexts()` in
  `frontend/src/lib/clips.js`; the CLI runs it through `scripts/audio_texts.mjs` so there is one
  source of truth. zh: story paragraphs. en: spelling words, paragraphs, every story word. ja: kana
  readings, paragraphs (in kana), every tappable phrase.
- **Storage:** clip id = hash(lang, voice, model, text), so unchanged text is never paid for twice
  and files never change. MP3s in the private S3 bucket under `audio/` (stories are copyrighted),
  served by `GET /api/audio/<id>.mp3` (public, immutable, byte ranges for Safari). `sets.audio` maps
  spoken text → clip id and travels in the bundle.
- **Device:** a text with a clip plays the MP3 (one reused `<audio>` element, for iOS); a missing
  or failing clip falls back to the device voice. Sync saves all clips to the `audio-clips` cache
  (the service worker serves it with range support); "Ready offline ✓" waits for them.
- Voices per language from `ELEVENLABS_VOICE_EN/_ZH/_JA` (local `.env` only, with
  `ELEVENLABS_API_KEY`; Render never calls ElevenLabs).

## 2026-12-10 — Taiwan stroke shapes: per-character adjustments

- Some textbook shapes differ from hanzi-writer-data only in a stroke's angle. First case: the flesh
  radical ⺼ on the left (腳): Taiwan writes its inner strokes as 點 + 挑, the data has two flat lines.
  AnimCJK's Taiwan data has the same flat shape for these, so it is no help here.
- `flask strokes adjust CHAR --rotate N:DEG [--preview f.svg] [--no-save]` rotates stroke N's outline
  and median together about its start (stays joined to the stroke it starts from) and saves the
  result as `char_overrides.data`, which the bundle and `/api/strokes` already prefer.
  `flask strokes reset CHAR` goes back to the standard data. 腳: 3:-30, 4:+30.

## 2026-12-10 — Homework Quest (focus display) built into this app

- Spec: `focusMode.MD`. Built as a separate module in the same service, not a second app: it shares
  login, student profiles, the database and deploy, and vocabulary tasks read the student's 生字 sets.
  Server code in `app/quest/`, tables prefixed `quest_`, screens at `/quest` (remote), `/quest/setup`
  and `/quest/display/<token>`.
- **Vocabulary levels are groups of characters** (owner's choice): a "Chinese vocab" task takes a 生字
  set and splits its characters into 1–4 balanced groups in order (10 → 3, 3, 2, 2). The display shows
  each group inside its level block, so the child sees which characters finish the level. This relaxes
  the spec's "only the task title as words" rule. Minutes per level still set the fill rate; a level
  completes only when the parent taps Level done (the fill stops at 90% by itself).
- A quest belongs to a **student**, not a household: buddy, settings and display link are per student
  (`quest_profiles`). Remote and setup use the existing adult login (no pairing codes or extra PIN).
  The display link's long random token is its only credential, like the QR login; "New link" revokes it.
- **Snapshots carry values at `server_now_ms`** (fog, earned, stats) plus the rates, instead of values
  "at mode start": replay computes everything up to now, and clients extrapolate from that moment with
  the same `advance()`. `tests/quest_vectors.json` runs in pytest and in `npm test` (node:test, so no
  vitest dependency).
- Parent actions go through `POST /api/quest/students/<id>/actions`; Socket.IO only pushes snapshots
  (simpler auth and tests, same latency). The display's heartbeat is an ordinary HTTP request every
  15 s, which also keeps a free Render instance awake during homework.
- **One gunicorn worker** (`--workers 1 --threads 50`), because Socket.IO runs without a message queue.
  Free Render plan for now; the cost is about a minute's wake-up at the start of a session after
  15 idle minutes.
- English-only wording, all in `frontend/src/quest/strings.js`. The display is designed at 915×412 and
  scaled to fit any screen (first used on a computer monitor). Nunito comes from Google Fonts like the
  app's other fonts (cached by the service worker), not self-hosted.
- Not built yet (spec M3–M4): ready check, breaks, editing task templates and mechanic settings,
  end-of-session summary and trends.

## 2026-12-10 — Vocab tasks: "characters this session" (a number), set optional

- What matters for an evening is how many characters he writes, not which ones, and it's often only
  part of a unit. A vocab task now takes **Characters this session** (1–60), split into the levels as
  before. Without a set the levels hold placeholders (`null` in `level_chars`) and the display draws
  one dot per character; picking a set shows its first N characters instead.

- Setup shows a **QR code** of the display link, and a **Fog** setting: "full fog after N minutes"
  (1–30, default 10, the spec's rate); it clears 3× faster, as in the spec. Stored in
  `quest_profiles.settings`; changes re-time a running session too, because replay uses the current
  settings.

- **Word strictness** (`settings.word_strictness`): `char` (default): after 寫 of a word, ↺ Again
  keeps the characters written within the 3-star slips and only asks for the others; stars come from
  the whole word (kept characters count with their earlier slips). `word`: the whole word again, in
  one go. Only in the 生字 practice screen for now.
  Made visible: each finished box turns light green (kept) or light yellow (to write again), and
  "↺ Again" sits under the boxes and only appears once every character is written, so a slip never
  stops the child: they keep going and know there is another chance at the end. The side panel's
  button became "↺ Start over" (whole word, any time).

- **詞語 are read aloud** like the English spelling words: `clipTexts` now lists each Chinese
  set's words (kind `word`), so `flask audio make --all --lang zh --kind word` records them. In
  詞語 mode, 寫 says the word when it starts (聽音寫詞語; not again when only the slips are redone),
  and 🔊 buttons replay it (also beside each word in 單字 mode). No clip → the iPad's Taiwan voice.

- **Stroke editor** (Stroke notes → ✏️ Redraw strokes): redraw a stroke with the Pencil, add,
  delete and reorder strokes, preview (animate / try writing), save as `char_overrides.data`.
  A drawn line is smoothed and simplified into the median; the outline is round blobs plus bands
  along it (all wound the same way, so the nonzero fill draws their union), easing to 80% width at
  the end. Rotating (`flask strokes adjust`) was not enough for shapes like ⺼ and 阝.

- **One character per level** is allowed: vocab tasks take up to 20 levels (time tasks stay at 4).
  A finished character every couple of minutes is a better motivator than a long level. Setup has a
  "1 per level" button, and while it's on, changing the count moves the levels with it. With more
  than 6 levels the display draws two rows of smaller blocks.

## 2026-12-10 — New pages after a deploy: unknown addresses wait for the update

- Problem: right after the Quest deploy, typing `/quest/setup` showed the saved (old) app, whose
  catch-all route redirected to `/`; the new version then installed and reloaded, but at `/`.
- Unknown addresses now open `NotFound.vue` instead of redirecting. If an older saved copy is running
  the page (there is a service-worker controller), it asks for an update; the new version reloads the
  page at the same address. Otherwise it shows "Page not found" with Home and **Update app**.
- **Update app** (parent dashboard and the iPad's parent screen, next to the version) unregisters the
  service worker, deletes the precache and reloads. The offline bundle, unsynced attempts (IndexedDB)
  and recorded audio clips are kept.

## 2026-12-10 — Sound effects (recorded files)

- Effects are MP3s in `frontend/public/sounds/`, listed by name in `frontend/src/lib/sfx.js` and
  precached by the service worker (`mp3` added to `globPatterns`), so they play offline. Played through
  Web Audio so one tap unlocks every effect and playback starts at once.
- First effect: `extra_life.mp3` plays on the Quest display whenever a level is passed (including the
  last level of a task or session).
- Browsers stay silent until a page is tapped once. The display ignores taps, so it listens on the
  window and shows "🔇 Tap screen for sound" until audio is unlocked. The same tap retries the screen
  wake lock.

## 2026-12-15 — Homework Quest: golden rings

- The usual evening is now the default: Chinese vocab, 10 characters, one per level, 2 minutes a
  level (Setup's first task and "+ Add task"; the seed template too). Fog default: full after 2 min.
- **Rings for time saved.** Each level has a clock (minutes_per_level, from when the level began:
  session start or the previous level/task). Passing it turns the time left into rings, 1 per 2 s
  (`ring_secs`). Wall-clock time, so drifting also eats into the clock. Skipping a task earns none.
- **Rings lost to fog.** While the fog is full, a ring is lost every 10 s (`ring_loss_s`), counted
  from the moment it became full; back on task, the fog drops below full and the count starts over.
  Never below 0.
- All in `replay()` / `advance()` (Python) and `extrapolate.js` (JS), with shared vectors, so undo
  and reloads stay exact. Rings are banked in `quest_profiles.rings` when a session ends; a session
  starts from the bank (`quest_sessions.rings_start`). A session replaced without being ended is
  banked as of 30 min after the parent's last action, so a forgotten session can't drain the bank.
- Display: the bank sits at the top of the buddy panel (never under the fog); next to the title,
  this level's pot (rings if passed now) and its clock. Passing a level plays the extra-life jingle
  first (3.5 s), then counts the rings up with one `ring.mp3` per ring (at most 60 sounds, ≤ 5 s);
  an undo during the jingle cancels the rings. A ring lost to fog plays
  `ring.mp3` backwards and shakes the counter. The remote shows the bank, the pot and a full-fog
  warning.

## 2026-12-17 — 第十課 去農場玩: set, 課文 and English story

- **New seed set "第十課 去農場玩"** (unit 10), built like 第九課: the 18 生字 from 我會寫的字 (p.98)
  in card order, with the words the lesson text highlights. Single highlighted characters are
  extended to the surrounding words (抬 → 抬起頭). **One word per main character: the one printed in
  blue in the lesson text** (owner's rule, 2026-12-20). Extra words first added from the text (景色,
  揮揮手, 非常有趣) were removed. 依 and 捨 share 依依不捨, and 放 and 假 share 放假. Readings follow the textbook: 和 ㄏㄢˋ (和我, 和小羊), 一堆堆/一隻/一起/一天
  ㄧˋ, 不捨 ㄅㄨˋ, 招呼 ㄏㄨ (not neutral).
- **課文** in `seed/private/readings.json` (git-ignored). The book prints the lamb's cry as zhuyin
  letters (ㄇㄧㄝ ×3), not 咩, so the text keeps those letters with no zhuyin over them. ElevenLabs
  is sent 咩 instead (`audio.SPOKEN`, used only for what is spoken; the clip is still keyed by the
  displayed text). The iPad-voice fallback still reads the letters.
- **English story** "Unit 10 A Day at the Farm" in `seed/private/english.json`: one spelling word
  per 生字 (10 core, 8 challenge). The 依依不捨 and 放假 pairs share one idea (leave/goodbye,
  free/holiday). The story uses forms `isFormOf` recognises (heard, waved, lifted, piles). Paragraph 1
  has no spelling word, as in the Chinese.
- **Taiwan notices for 近 and 遠:** the textbook writes 辶 as 4 strokes and the stroke data has 3
  (the card totals are 8 and 14, the data 7 and 13). They were added to `TAIWAN_NOTICES`, which
  `flask seed` creates.

## Homework Quest: named tasks and the ring log

- **Tasks are named by the parent** ("L9 生字", "Math p.34") instead of picked from templates. The name box
  suggests recent names (localStorage, per child) and restores their levels, minutes, icon and set.
  Tapping the icon cycles through pen/book/math/list/star. A 生字 set is optional and shows one character
  per level on the display (dots once the set runs out). All tasks allow up to 20 levels. The old
  `template_id`/`count` request still works, so pages already open keep working.
- **Ring log** (`/quest/rings`, linked from Setup and the Remote): running total at the top, then newest
  first: one row per task worked on (levels passed, average time per level = time between level
  passes, rings won), one row per session for rings lost to fog, one row per reward.
- **Using rings** (`quest_ring_uses`: amount, note) can't take the total below zero. During homework it
  is also a `rings_used` event in the session, so the replayed balance (display, remote) drops at once.
  Otherwise it comes straight off the bank.
- `quest_sessions.rings_end` saves the balance when a session ends, so fog losses can be worked out:
  start + won − used − end.

## One login, parent mode / child mode (2026-12-20)

- **Landing page is the adult login** (`/login`; `/admin/login` still works). Child sign-in by class code
  (`/join`) and QR links stay for shared/class iPads, as a secondary button.
- **Child mode** (`POST /auth/child-mode`): the adult picks one of *their own* children (nav button or the
  row on the Children page). The adult login stays in the session cookie and the student is added. It is
  refused until a parent PIN is set, so there is always a way back.
- **Parent mode** (`POST /auth/parent-mode {pin}`): from the child's ⚙ Parent screen. The PIN is checked
  on the device (cached hash) and again on the server, then the student is dropped from the session. In
  child mode the router sends every parent page to the PIN screen first.
- Switching children syncs the previous child's unsent results under their session first (when the
  adult owns them), then clears the device bundle.
- **Master account**: `MASTER_EMAIL` env var, or the first adult created if unset. `is_master` is in
  `/api/me`. The master sees Sets, Decks, Scan, Strokes, Homework Quest; other parents see Children
  (settings, progress, QR, PINs) and Child mode. Server side, stroke overrides (global data) are
  master-only; sets/decks were already per owner. Open: how other parents' children get the master's
  decks (deck assignment currently needs the adult to own the group).

## Sound: one audio context, word clips through Web Audio (2026-12-20)

- Stroke blips sometimes went silent: their AudioContext was never resumed after iPadOS suspended or
  interrupted it (backgrounding, speech, an `<audio>` clip taking the audio session). Now one shared
  context (`lib/audioctx.js`) for blips, Quest effects and word clips, resumed on every tap
  (capture-phase listener), and a tone waits for the resume instead of being dropped.
- Word 🔊 clips play through Web Audio: decoded once (each practice screen preloads its set's item
  words), leading silence skipped, no reload per tap, and no audio-session takeover. Web Audio can't
  slow a clip without lowering the pitch, so word clips play at 1.0 (was 0.9); with the "slow" speed
  setting, and for paragraphs, the `<audio>` element is still used.

## 2026-12-20 — Homework Quest: Pause

- A **Pause** button on the remote (next to Undo) sets the mode to `paused`, for a break. Nothing
  moves while paused: fog, level fill, ring loss and the focus/drift stats stand still, and the
  level's ring clock stops. On resume the clock's start moves forward by the length of the break, so
  a break never costs rings.
- Resume (the big card or the small button) goes back to the mode before the pause (`resume_to` in
  the snapshot), so a pause while off task resumes off task.
- Level done and Next task still work while paused. Pause is a `mode_set` event, so Undo takes it back.
- The display shows the buddy's waiting pose with a "Break time" note, without the amber off-task border.

## 測驗 Test screen with a Bubble Blaster reward (2026-12-20)

- `/test/:setId` (Chinese sets; linked from the home card and the Practice header). The child picks
  單字 or 詞語 and random order (on by default; both remembered on the device). Every target is 寫
  from memory with no outline, whatever the settings say; only zhuyin, the meaning (per
  `write_mode.show_meaning`) and 🔊 for words are shown, and in 單字 the words around the character
  with it masked. Stroke hints follow `hint_after_misses`, as in test mode.
- **Correct = 3 stars at the first try** (the parent's `stars.three` rule). With slips: ↺ Again (keeps
  the good characters of a word, as in Practice) or Next. Every finished try is recorded as a normal
  `write` attempt, so stars and progress count as usual. The end screen shows first-try score, the
  missed ones with their answers, and "Test the missed ones".
- **Reward:** after every `reward_game.every` correct answers (default 3; 0 = off; correct after ↺ Again
  counts too, once per question, so a child who keeps trying still earns games; the score stays first-try) a
  "Play Bubble Blaster" button replaces Next; the game runs full screen for `reward_game.seconds`
  of playing time (default 90, over as many games as fit), then Back returns to the next question.
- **English sets** use the same screen (linked from the home card and the Spell header): the set's
  spelling words, spoken at the start and on 🔊 Listen, one Scribble box per letter (`SpellBoxes`,
  `spell` mode), meaning per `spelling.show_meaning`, letter-by-letter or Done checking per
  `spelling.feedback`. Correct = 3 stars = no slips (`spellStars`); Again clears the boxes; attempts
  are recorded as `spell`. Same reward and end screen. Japanese sets have no Test screen yet.
- The game is `frontend/public/games/bubble-blaster.html`, an offline copy of the owner's
  `bubble-blaster.html`: no Google Fonts, best score in localStorage, `?seconds=` time limit, posts
  `{source: 'bubble-blaster', type: 'done'}` to the app. Precached; `/games/` is kept out of the
  service worker's navigation fallback so the iframe gets the game, not the app shell.

## 2026-12-21 — 第十一課 幸福湯圓; stroke-order check against the textbook

- **Set "第十一課 幸福湯圓"** (unit 11): 18 生字 in card order (p.106), one blue word each. 米 and 團 share
  糯米團. 粉 has two blue words (芝麻粉, 南瓜粉), so 粉 takes 芝麻粉 and 南 takes 南瓜粉. 變成 is blue
  but 變 is not a 生字. The diary heading (十二月二十一日 星期日 天氣) is not part of the 課文 paragraphs.
  Readings follow the book: 和 ㄏㄢˋ (我和妹妹, 和芝麻) and ㄏㄨㄛˋ (和在一起), 一個個 ㄧˊ ㄍㄜˋ, 哇 ㄨㄚ.
- **English story** "Unit 11 Happy Rice Balls": one spelling word per 生字 (13 core, 5 challenge).
- **Stroke check:** each character's data is drawn with numbered stroke starts (overrides first) and
  compared with the card's numbers and stroke counts. Two differ:
  - **升:** the textbook order is 撇 撇 橫 豎 and the data's is 撇 橫 撇 豎. This is fixed with the new
    `flask strokes adjust CHAR --order 1,3,2,4`, which reorders outlines, medians and `radStrokes`
    together. `flask strokes reset 升` undoes it.
  - **陽:** the left 阝 is 3 strokes in Taiwan and 2 in the data, as for 隨. There is a notice in
    `TAIWAN_NOTICES` (splitting a stroke needs hand-drawn outlines).

## 2026-12-24 — Bubble Blaster shop: helpers bought with Homework Quest rings

- **Items:** 💣 bomb (every bubble pops; small ones leave their prizes, big ones split), 🛡 force field
  (7 s: the rocket smashes through bubbles instead of losing a life), ⏱ +30 seconds of round time.
  Their random drops in the game are switched off (`false&&` in the drop code) so they only come from
  the shop for now.
- **Buying:** on the 測驗 Test start screen only, online only (the server checks the ring balance).
  Default prices 50 / 60 / 80 rings, set per child under `reward_game.prices`. A purchase goes through
  `quest.service.use_rings`, so it shows in the parent's ring log as "Bubble Blaster: …".
- **Holding:** at most one of each, kept in `quest_profiles.shop_items` (item → purchase id) until used,
  so an unused item carries over to the next test. The device keeps a copy so items work offline.
- **Using:** a round's game gets `?items=bomb,shield,time` and shows a 64 px button for each at the top
  right of the play area (the rocket can't fly that high). Each works once per round and posts
  `{type: 'used', item}`. The app removes it at once and queues `{item, id}` for `POST /api/shop/use`.
  The server clears an item only if `id` matches the purchase it holds, so a late or repeated send
  can't wipe a newer purchase.
- The service worker now ignores the game's `seconds` and `items` query parameters, so the precached
  game page also opens offline with them.

## 2026-12-26 — Test level: Chinese stroke accuracy gets stricter with each test of a set

- 1st finished test of a set is **Gentle** (leniency 1.3), the 2nd **Normal** (1.0), and the 3rd and
  later **Test** (0.75). Counted separately for 單字 and 詞語. It is never looser than the child's own
  `strictness` setting, so a parent who picked Test gets Test every time.
- A test counts when a full run reaches the results. "Test the missed ones" uses the level of the test
  it follows and does not count. The count is kept on the device (localStorage `testLevels`).
- The attempt's `settings_snapshot` records the strictness actually used.
- English spelling tests are unchanged (stroke accuracy does not apply).

## 2026-12-27 — Test tracks: 3 tests with Bubble Blaster per set and kind (replaces 2026-12-26)

- Each set has a **track** per kind: 單字 and 詞語 for Chinese, the spelling words for English. A track
  is **3 tests**: Level 1 Gentle, 2 Normal, 3 Strict for Chinese stroke accuracy, **always starting at
  Gentle whatever the parent's strictness setting**. English spelling is the same at every level.
- Those 3 tests come with Bubble Blaster rounds (and the shop). After the 3rd, the set can still be
  tested (Strict for Chinese) but **without the game**.
- A test counts when a full run reaches the results, whatever the score; skipped answers count as
  missed. "Test the missed ones" belongs to the test before it (same level, still with the game).
- **Record:** the start screen shows both tracks with 3 steps each (✔, colour by level, score
  right/total) and a 🏆 when all 3 are done. Kept on the device in localStorage `testRecords`
  (`'setId:char'` → `[{right, total, at}]`). Counts from the 2026-12-26 version are carried over as
  done tests without scores.
- How often the game comes (`reward_game.every`) is now a choice list in parent settings: no game,
  or every 2–6 correct answers.
