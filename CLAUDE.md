# CLAUDE.md — 生字 Writing Practice App

Handover brief for Claude Code. Read this whole file before writing code. The working prototype is in `prototype/` and the first two vocabulary sets are in `seed/sets.json`.

## 1. What we are building

A self-hosted web app (PWA) for practising Traditional Chinese character writing on an iPad with an Apple Pencil, aimed at Taiwanese primary-school writing tests (生字 / 造詞).

- Built first for one child, but **designed for more students later** (other families or a small class).
- Content is organised as **sets** (one per textbook unit or worksheet). Each set has **main characters**, and each main character has **2–3 words** (2–4 characters each, e.g. 國民, 國父, 馬到成功).
- Sets are grouped into **decks** to practise for a specific writing test.
- The child practises in three modes: **看 Watch** (stroke-order animation), **描 Trace** (trace over an outline), **寫 Write** (from memory, cued by zhuyin only). Stars reward accuracy.
- It must **load on Wi-Fi and then run fully offline** on the iPad, syncing progress when back online.
- **Parents/teachers control** colour scheme and accuracy requirements per child.
- A **slide/presentation view** of each deck is required; its exact format will be specified later (see §11).

## 2. Stack (match the owner's other projects)

- **Backend:** Flask (Python 3.12), SQLAlchemy 2.x, Alembic migrations, Flask session cookies for auth.
- **Database:** Neon Postgres. Use a **new database inside the existing Neon project** (or a separate schema) — no new Neon project needed. Connection string in `DATABASE_URL`. Expect cold starts after idle; the PWA cache hides this from the child.
- **Frontend:** Vue 3 + Vite, built into static files served by Flask. PWA via `vite-plugin-pwa` (Workbox). IndexedDB via `idb`.
- **Writing engine:** Hanzi Writer **3.7.3** (npm `hanzi-writer`), stroke data from **hanzi-writer-data 2.0.1**, self-hosted (see §6).
- **File storage:** S3 for uploaded worksheet scans only.
- **Hosting:** Render, one web service (Flask serves API + built frontend). Free instances sleep when idle; the offline-first design makes that acceptable, but a paid instance avoids the cold start for parents.

## 3. Users and login (informal, multi-student ready)

Two levels:

- **Adults** (role `parent` or `teacher`): email + password (hashed with werkzeug/argon2). Optional later: emailed magic link. Adults own groups, students, sets and decks. Reuse the invite-only pattern from the English Explorers project if convenient.
- **Students** (children): **no email, no password**. A student is a profile under a group with a nickname and an avatar. Two ways to sign in:
  1. **Personal QR code / link** containing a long random `login_token`. Opening it on the iPad sets a long-lived session cookie (e.g. 1 year).
  2. **Shared iPad:** enter group **join code** → tap avatar → optional **4-picture PIN**.
- Store only a nickname for children: no real names, emails or birthdays.
- **Parent controls on the device** are behind a 4-digit parent PIN (stored hashed on the adult record, cached on device) so children cannot change settings.

## 4. Data model (first pass)

```
adults(id, email UNIQUE, password_hash, role, parent_pin_hash, created_at)
groups(id, owner_id→adults, name, join_code UNIQUE, created_at)
students(id, group_id→groups, nickname, avatar, pin_hash NULL, login_token UNIQUE, created_at)
student_settings(student_id PK→students, settings JSONB, updated_at)

sets(id, owner_id→adults, title, unit NULL, shared BOOL default false, created_at, updated_at)
set_items(id, set_id→sets, char CHAR(1), zhuyin, meaning, sort)
item_words(id, item_id→set_items, word, zhuyin JSONB  -- one string per character,
           meaning, sort)
decks(id, owner_id→adults, title, test_date NULL, created_at)
deck_sets(deck_id, set_id, sort)
deck_assignments(deck_id, group_id, assigned_at)

char_overrides(char PK, data JSONB, note, updated_at)   -- Taiwan-standard stroke fixes (§6)
scans(id, owner_id, s3_key, status, extracted JSONB, created_at)

attempts(id UUID PK  -- generated on the client, makes sync idempotent,
         student_id, target_type ('item'|'word'), target_id, mode ('watch'|'trace'|'write'),
         mistakes INT, stars INT, duration_ms INT, settings_snapshot JSONB,
         client_created_at, received_at)
```

Notes:
- A word belongs to one main character for now. Keep `item_words` separate so a later `words` table can be shared across sets without a rewrite.
- Best stars per target = `max(stars)` over attempts; compute in a view or cache it.
- Zhuyin is stored per character so words render vertically beside each 田字格.

## 5. Offline-first design (required)

- The PWA precaches the app shell. When online, the app downloads a **bundle** for the signed-in student: assigned decks → sets → items → words, the student's settings, and stroke data for **every character** in them. Show a clear **"Ready offline ✓"** state and a **Download for offline** button.
- Store the bundle in IndexedDB. Stroke JSON can live in the Workbox cache or IndexedDB.
- Attempts are written to an IndexedDB **outbox** first, then POSTed in batches when online (`navigator.onLine` + retry with backoff). The server upserts by attempt `id`, so double-sending is harmless.
- On reconnect: flush the outbox, then fetch bundle changes (use `updated_at` / an ETag per bundle).
- iOS: tell parents to **Add to Home Screen**. Home Screen web apps keep storage far more reliably than sites opened in Safari, which iOS can clear after a period of non-use.

## 6. Writing engine details

- Port the logic from `prototype/index.html` (single-file, vanilla JS) into Vue components: `WritingBoard` (one 田字格 + one HanziWriter instance), `WordBoard` (row of 1–4 boards, quizzes characters in sequence), `ModeSteps`, `StarBar`.
- Self-host stroke data: copy the needed `hanzi-writer-data` JSON files into a static path (or serve all ~9,500 from `/strokes/<char>.json`); pass a `charDataLoader` that checks `char_overrides` first. Never depend on the jsDelivr CDN at runtime (offline requirement).
- **Taiwan vs mainland stroke differences.** hanzi-writer-data comes from Make Me a Hanzi (outlines traced from Arphic kaishu fonts) and follows **mainland stroke rules**. Known differences from Taiwan MOE standard relevant so far: **阝 on the left** (3 strokes in Taiwan, 2 in data — e.g. 隨), **艹** (4 in Taiwan, 3 in data — e.g. 著), and **成** (may differ). Plan: `char_overrides` table + an admin screen to flag a character as "Taiwan order differs"; at minimum show a notice on those characters. Later: hand-built overrides.
- Placement: measured across the 18 prototype characters, glyphs are centred within ~4% horizontally and sit 1–5% above centre, filling ~80–90% of the square. Acceptable; the trace mode teaches placement.
- Colours are explicit hex values passed to Hanzi Writer (don't rely on CSS `light-dark()`: older iPad Safari doesn't support it, which caused a white-on-white bug in the prototype). Default: strokes `#e8770e` (orange), outline `#d9d3c4`, drawing `#2f7d5a`, paper `#fffdf6`, hint highlight `#ff9a1f`.
- 寫 mode must not reveal the answer: the character strip shows **zhuyin only**, and the target character in word lists is masked (`？`) until completed.

## 7. Parent controls (`student_settings.settings` JSON)

```json
{
  "colors": {"stroke": "#e8770e", "outline": "#d9d3c4", "drawing": "#2f7d5a", "paper": "#fffdf6", "theme": "light"},
  "strictness": "normal",          // gentle | normal | test  → Hanzi Writer leniency 1.3 | 1.0 | 0.75 (tune on device)
  "hint_after_misses": 3,          // 0 = never
  "write_mode": {"show_meaning": true, "faint_outline": false},
  "stars": {"three": 0, "two_max_slips_per_char": 3},
  "unlock_write_after_trace": false,
  "sound": true
}
```
Settings are part of the offline bundle; a settings snapshot is stored with each attempt so results stay interpretable.

## 8. Adding vocabulary

- **Handwriting (primary):** the add/edit-set form uses ordinary text inputs. iPadOS **Scribble** already converts Apple Pencil handwriting to Traditional Chinese, so no recognition model is needed.
- **Scans (secondary):** upload photo → S3 → extract main characters and words with the Claude API (vision) → **review screen** (always human-confirmed; children's handwriting is often ambiguous and words may be partly written in zhuyin) → save. The owner may also run this through Claude Code on a remote-connected iPad.
- **Zhuyin:** auto-generate with `pypinyin` (`Style.BOPOMOFO`), phrase-aware for words, then show for confirmation. Polyphonic characters (e.g. 更 ㄍㄥ/ㄍㄥˋ, 著 ㄓㄠˊ/ㄓㄨˋ) are where it will be wrong. Neutral tone is written with `˙` **before** the syllable (e.g. 子 in 毯子 → `˙ㄗ`); normalise pypinyin output to that.
- **Meanings:** CC-CEDICT lookup (note CC BY-SA licence) or Claude, always editable.

## 9. API sketch

```
POST /api/auth/login | /logout                     (adults)
GET  /api/auth/student/<login_token>               (sets student session, redirects to app)
POST /api/auth/student/pin                         {join_code, student_id, pin}
GET  /api/me
CRUD /api/groups, /api/students, /api/sets, /api/sets/<id>/items, /api/items/<id>/words, /api/decks
POST /api/decks/<id>/assign                        {group_id}
GET  /api/students/<id>/settings | PUT
GET  /api/bundle                                   (student: everything for offline, with ETag)
POST /api/attempts/batch                           (idempotent upsert by id)
GET  /api/progress?student_id=                     (parent view: stars per item/word, weak items)
POST /api/scans  → GET /api/scans/<id>             (upload, extraction status, extracted data)
POST /api/zhuyin                                   {text} → suggested zhuyin per char
```

## 10. Build order

1. Repo skeleton: Flask app factory, config from env, SQLAlchemy models, Alembic, Vite + Vue 3, Flask serving `dist/`. Render `render.yaml`.
2. Adult auth, groups, students, QR login links.
3. Sets / items / words CRUD + seed loader for `seed/sets.json`.
4. Writing screens ported from the prototype (character mode + word mode), using self-hosted stroke data.
5. Attempts + stars; offline bundle, IndexedDB outbox, PWA install flow.
6. Parent settings + parent PIN on device.
7. Decks + assignment + parent progress view (weak characters first).
8. Scan upload → Claude extraction → review screen; zhuyin suggestions.
9. Slide/presentation view (format TBC, §11).

## 11. Open items (ask the owner)

- **Slide/presentation format:** to be specified. A previous Claude Slides deck showed, per character: a large 田字格 with zhuyin on the right, the two words in small 田字格 with zhuyin, English glosses, and a practice row (2 grey trace characters + 3 empty boxes). Keep the deck view data-driven so it can render on screen, print to PDF, or export `.pptx` (python-pptx) later.
- Unit number for the second seed set.
- Confirm three words read from the child's zhuyin: 更新, 法則, 於今. 暖酒 was kept as written.
- Whether words should become shareable across sets.
- Whether parents need email notifications or reports.

## 12. Conventions

- All user-facing Chinese in Traditional characters; zhuyin rendered vertically to the right of characters, as in Taiwanese textbooks.
- Child-facing UI: big targets (≥44px), short bilingual encouragement (e.g. "太棒了！ Perfect!"), no timers by default.
- Escape all user-supplied text; never render it as HTML.
- Environment variables: `DATABASE_URL`, `SECRET_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `S3_BUCKET`, `ANTHROPIC_API_KEY`.
- Keep a `docs/decisions.md` log of design decisions as they are made.
