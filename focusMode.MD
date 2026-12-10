# Homework Quest — Build Handoff

Working name. A home app that turns a child's evening homework into a calm, visual "quest". A parent runs it from their phone; an old phone mounted above the desk shows the child a non-interactive ambient display with a study buddy, a task map, level progress and a "fog" that rolls in when he drifts off task and clears when he's back.

The design was explored on a Claude design canvas (private to the owner; screenshots can be supplied on request). Everything needed to build it is specified below — do not wait for the canvas.

---

## 1. Goals and non-goals

**Goals**
- Give the child the feeling of "others working around me" (body doubling) through a buddy character who works when he works.
- Make focus vs. distraction visible without punishment that sticks: distraction is discouraging but always recoverable.
- Keep the child's display calm and glanceable. The display must never become the distraction.
- Keep the parent's control to one thumb on one screen.
- Record an event log so stats (time per level, focus ratio, trends) come for free.

**Non-goals for the first build**
- Child self-control or voice control (deferred).
- Camera "peek" streaming (deferred, spec in §12).
- Multi-family / multi-tenant. One household, one child to start. Keep `child_id` out of v1 unless it's free; don't design it out.

---

## 2. Devices and roles

| Role | Device | Route | Notes |
|---|---|---|---|
| Display | Pixel 6a, landscape, mounted above desk | `/display` | Non-interactive. Fully Kiosk Browser. Always on while plugged in. |
| Remote + setup | Parent's own phone | `/remote`, `/setup` | Installed as a PWA. Portrait. |
| Spare display | Pixel 3a or Lightning iPhone | `/display` | Optional second screen. iPhone uses Guided Access. |
| Server | Render web service (Starter, always on, Singapore region) | — | Flask + Flask-SocketIO + Postgres on Neon. No hardware at home beyond the phones. |

The display phone's viewport is about **915 × 412 CSS px** in landscape. Design for that size; the layout should scale reasonably on other phones.

---

## 3. Stack

- **Backend:** Python 3.12, Flask 3, Flask-SocketIO 5 (`async_mode="threading"` with `simple-websocket`; no eventlet/gevent), SQLAlchemy 2.
- **Database:** Postgres on Neon in production (`DATABASE_URL`); SQLite for local dev and tests. Keep SQL portable (no Postgres-only features), and use Alembic migrations. Render's filesystem is ephemeral, so never write state to local files.
- **Hosting:** Render web service, Starter instance (always on; the free tier spins down after 15 minutes idle and takes about a minute to wake), Singapore region. Run `gunicorn -w 1 --threads 50 "server.app:create_app()"`. **Exactly one worker**: Flask-SocketIO with more than one needs a message queue, which isn't needed for one family. Flask serves the built Vue app as static files from the same service, so there's a single origin and no CORS.
- **Timers on a hosted server:** break expiry and grace run in a background thread inside the single worker. On boot (deploys restart the service), rebuild pending timers by replaying active sessions.
- **Frontend:** Vue 3 + Vite, one app with three route groups. `socket.io-client` 4.x (check compatibility with the installed python-socketio version; a mismatch fails silently).
- **PWA:** `vite-plugin-pwa` (manifest + service worker caching the app shell). Display orientation landscape, remote portrait. Use the Screen Wake Lock API on the remote during a session.
- **HTTPS:** required for service workers and (later) camera access. Render provides it automatically. Dev: localhost (secure context), or `vite --host` plus mkcert only if testing on the real phones over the LAN.
- **Config:** `DATABASE_URL`, `SECRET_KEY`, `PARENT_PIN_HASH` and `APP_TZ=Asia/Taipei` (for `local_date` and summaries) come from env vars. Add `render.yaml`.
- **Tests:** pytest (backend), vitest (frontend).
- **Font:** Nunito (Google Fonts, weights 500/700/800/900). Self-host it in the build so the display works offline.

Suggested layout:

```
homework-quest/
  server/
    app.py            # Flask app factory, SocketIO init
    models.py         # SQLAlchemy models
    events.py         # event types, validation, append
    replay.py         # pure replay -> snapshot (the core logic)
    api.py            # REST blueprint
    sockets.py        # Socket.IO handlers
    tests/
  web/
    src/
      display/        # display views + Pip component
      remote/         # live remote, ready check
      setup/          # tonight's homework, task list, buddy, settings
      shared/         # socket client, snapshot extrapolation, tokens
    tests/
  shared/
    test-vectors/     # JSON fixtures used by BOTH pytest and vitest
  docs/
    HANDOFF.md
    DEVICE_SETUP.md   # kiosk + HTTPS + battery notes (write in M5)
```

---

## 4. Core architecture: an event log with replayed snapshots

**The append-only event log is the source of truth.** Current state is never stored directly; it is derived by replaying events.

1. A client sends an `action` over Socket.IO.
2. The server validates it, stamps it with server time, and appends an `event`.
3. The server replays the session's events into a **snapshot** and broadcasts it to every connected client.
4. Clients **extrapolate** time-based values (fog, fill, break countdown) locally from the snapshot, using `requestAnimationFrame`. **Do not broadcast fog every second.**
5. On reconnect, a client just receives the latest snapshot and is back in exact sync.

Time-based values are piecewise linear within a mode, so extrapolation is exact. The snapshot carries the values *at the moment the current mode began* plus the rates.

**Clock:** server time is authoritative. Every snapshot includes `server_now_ms`; clients compute an offset and use server time for all extrapolation.

### 4.1 Mechanics (all rates configurable in settings)

Modes: `on` (on task), `off` (off task), `break`, plus `paused` / `idle` outside an active session.

**Fog** (0–1, clamped):
- `off`: +1/600 per second (full fog after ~10 minutes of drift)
- `on`: −1/200 per second (clears 3× faster than it comes in)
- `break`: frozen

**Earned fill of the current level** (0–1):
- `on`: + 1 / (minutes_per_level × 60) per second, **capped at 0.9**. The bar never completes by itself.
- `off` / `break`: unchanged
- `level_done`: the display animates the fill to 1.0 and celebrates, then the next level starts at 0.
- Finished levels and finished tasks are **never** drained.

**Shown fill** (what the display draws):
`shown = earned × (1 − drain_strength × fog)`, with `drain_strength` defaulting to 0.6.
- Draw a **vertical dashed marker** across the bar at `earned` (the furthest point reached). The fill slides back behind it under fog and climbs back to it on recovery.
- Animate with CSS transitions: slow while draining (~3 s per change), faster while recovering (~1.5 s).

**Breaks:**
- When the parent taps Break, they pick a length: 3, 5 or 10 minutes (configurable list).
- The display shows a countdown.
- At zero, the display shows Pip standing up ("break over") for a **60-second grace period**. After that the server appends a `system` event switching the mode to `off`, so the fog resumes without the parent noticing.
- The parent can end a break early (→ `on`) or extend it by +2 minutes.
- Optional per-evening break budget (total minutes and/or count) shown on the remote ("1 break left"). Default: off.
- Break time counts as neither focus nor drift in the stats.

**Undo:** append an `undo` event that references a target event. Replay skips undone events. Only the most recent parent action that hasn't been undone can be undone; repeated undo walks backwards.

The server must run a lightweight scheduler (a thread timer or a check on each tick of a 1 s loop) for break expiry and grace. On server restart, rebuild any pending timers from the replay.

---

## 5. Data model

```
buddy               id, name (default "Pip"), color (hex, default #4DA3FF)
task_template       id, name, icon, default_levels (1–4), default_minutes_per_level,
                    sort, archived
checklist_item      id, label, icon, sort, active
settings            single row/JSON: fog_in_per_s, fog_out_per_s, drain_strength,
                    fill_cap, break_lengths[], break_grace_s, break_budget_min,
                    break_budget_count, buddy_notes{state: [strings]}
session             id, local_date, created_at, started_at, ended_at, status
                    (setup | ready_check | active | ended)
session_task        id, session_id, template_id, name (snapshot), icon (snapshot),
                    position, levels (1–4), minutes_per_level
event               id, session_id, ts_ms (server), type, payload (JSON),
                    source (remote | display | system), undone (bool, derived
                    or materialised)
device              id, role (display | remote), token, label, last_seen_ms
```

Seed data:
- Task templates: Math textbook, Math worksheet, Chinese reading, Chinese vocab, Chinese word list.
- Checklist: Bathroom, Water, Tissues, Sharp pencils, Eraser, Ruler, Desk ready.
- Icons are a small fixed set of keys (`math`, `pen`, `book`, `list`, `door`, `water`, `tissue`, `pencil`, `eraser`, `ruler`, `desk`, `star`) mapped to inline stroke SVGs.

### 5.1 Event types

| type | payload | notes |
|---|---|---|
| `session_created` | tasks[] | from setup |
| `ready_check_started` | — | |
| `checklist_set` | item_id, done | toggles a tick |
| `session_started` | — | needs every active checklist item ticked (allow a parent override) |
| `task_started` | session_task_id | automatic after the previous task is done |
| `mode_set` | to: on/off/break, break_seconds? | |
| `break_extended` | seconds | |
| `level_done` | session_task_id, level | the last level completes the task |
| `task_skipped` | session_task_id | "Next task" button |
| `undo` | target_event_id | |
| `session_ended` | — | hold-to-confirm on the remote |

### 5.2 Snapshot shape (server → clients)

```json
{
  "server_now_ms": 0,
  "session": { "id": 1, "status": "active" },
  "buddy": { "name": "Pip", "color": "#4DA3FF" },
  "tasks": [
    { "id": 1, "name": "Math worksheet", "icon": "math", "levels": 2,
      "minutes_per_level": 12, "state": "done" },
    { "id": 2, "name": "Chinese vocab", "icon": "pen", "levels": 4,
      "minutes_per_level": 8, "state": "current", "levels_done": 1 },
    { "id": 3, "name": "Chinese reading", "icon": "book", "levels": 3,
      "minutes_per_level": 10, "state": "waiting" }
  ],
  "mode": "off",
  "mode_since_ms": 0,
  "at_mode_start": { "fog": 0.05, "earned": 0.62 },
  "rates": { "fog_in": 0.001667, "fog_out": 0.005, "fill_per_s": 0.002083,
             "fill_cap": 0.9, "drain": 0.6 },
  "break": { "ends_ms": null, "grace_ends_ms": null },
  "checklist": [ { "id": 1, "label": "Bathroom", "icon": "door", "done": true } ],
  "celebrate": null,
  "stats": { "focus_s": 2040, "drift_s": 360, "break_s": 300 },
  "presence": { "display_online": true, "display_last_seen_ms": 0 },
  "can_undo": true
}
```

`celebrate` is set once, `{kind: "level" | "task" | "session", id}`, on the snapshot that follows a `level_done`. The display plays it once, keyed by event id.

---

## 6. Socket.IO and REST

**Rooms:** one room per household. Clients join with `{role, token}`.

Client → server:
- `join` `{role, token}` → the server replies with the full snapshot.
- `action` `{type, payload, request_id}` → appended and broadcast; the server replies `{ok, request_id}` or `{error}`.
- `heartbeat` (display, every 15 s) → updates `last_seen`. The remote shows "Display live" if seen within 40 s, otherwise "Display offline".

Server → clients:
- `snapshot` — full snapshot after every append, on join, and on timer events (break expiry, grace).

REST (`/api/…`, JSON):
- CRUD: `templates`, `checklist`, `buddy`, `settings`
- `POST sessions` (creates a session with tasks), `GET sessions/current`
- `GET sessions/:id/stats`, `GET stats/summary?days=14`

**Auth:** v1 uses device tokens. Pair a device by opening `/pair?code=XXXX`, where the code is shown on the remote's settings page; the token is stored in localStorage. The remote and setup pages also require a 4-digit parent PIN. Never expose remote actions to a display token.

---

## 7. Display spec (`/display`)

**Global rules**
- Dark UI built for OLED: background `#0A0E14`, panels `#111823`.
- No touch handling at all (`pointer-events: none` on the root). Guided Access or Fully Kiosk also block input.
- **The only words about the task are its title.** Everything else is shapes and the buddy. The one exception is the short note under the buddy.
- Calm while focused: no motion except slow fill and fog transitions. Celebrations only at level, task and session completion.
- Burn-in: move the whole layout by a few px every ~2 minutes.
- Auto-reconnect with backoff. If disconnected for more than 30 s, show only a small dot in a corner (never a big error).

**Layout (915 × 412, 28 px padding, 28 px gap)**
- **Left panel (290 px wide):** the buddy SVG (~220 px) and a one-line note under it, 18 px / 700.
- **Right column:**
  1. Task title, 48 px / 800.
  2. Level row: one block per level in the current task (1–4), 72 px tall, 18 px radius, 12 px gap.
     - Done: solid accent.
     - Current: 4 px accent border on `#13263D`, filled with the **shown** fill, plus the dashed marker at **earned**.
     - Waiting: `#1A2330`.
  3. **Task map** (64 px): one node per task plus a finish star, joined by links.
     - Done: 40 px accent circle with a tick; solid 6 px accent link.
     - Current: 58 px ring with the subject icon and a soft halo. Accent normally, amber `#F5A524` when off task, dashed purple `#8C7FE0` during a break (as the next task).
     - Waiting: 40 px `#1A2330` circle with a grey icon; dashed link.
     - Finish: a grey star outline that turns gold `#F5C451` when everything is done.

**States**

| State | Visuals | Buddy pose | Example notes |
|---|---|---|---|
| Idle | Pure black screen (OLED off) | — | — |
| Ready check | Title "Ready check" plus a 2-column grid of checklist rows (icon, label, tick). A tick pops in (scale 0.2→1.25→1, 350 ms) when the parent taps. | Holding a clipboard | "Pip's checking the list" |
| Focused | As above. Fog 0. | Writing, eyes down | "Pip is working too", "Nice and steady" |
| Off task | 3 px amber inset border. The fog overlay covers the right column: layered radial grey gradients plus `backdrop-filter: blur(5px)`, opacity = fog. Fill draining. | Pencil down, eyes up, thought bubble "…", desaturated colour | "Pip is waiting for you" |
| Recovering (on, fog > 0) | Fog thinning; fill climbing with a soft glow on its leading edge. | Determined brows, writing | "Pushing the fog away!" |
| Level complete (~6 s) | Static confetti, gold star, current block turns gold, then back to Focused on the next level. | Arms up, happy eyes | "Level 2 done — woohoo!" |
| Task complete | Like level complete, plus the map node ticks and the link fills. | Cheering | "On to the next one!" |
| Break | Big countdown 96 px / 800 (tabular numbers), purple progress bar, the next task's title in grey, map with the next node dashed purple. | Eyes closed, cup of water, purple body | "Pip's having a drink" |
| Break over (grace) | Countdown at 0:00, gentle pulse. | Standing up | "Back to it!" |
| Session complete | Full map ticked, gold star, big celebration. | Cheering | "All done tonight!" |

Buddy notes come from editable lists per state (settings). Pick one at random when a state starts, and don't repeat the previous one.

**Buddy ("Pip") SVG:** an original, simple character in a 200×200 viewBox. A desk line at y=150; an ellipse body (rx 56, ry 50) in the buddy colour with a white belly highlight at 18% opacity; two white eyes (r 10) with dark pupils whose position shows gaze (down = working, up = waiting); a yellow pencil `#F5C451`; paper on the desk. Build it as a Vue component with a `pose` prop and the colour from the buddy settings. Keep the poses as variants of one SVG so transitions between them are easy.

---

## 8. Remote and setup spec (parent phone, portrait, 390 × 844)

Background `#0F141B`, cards `#18202B`, borders `#2E3B4D`. All touch targets at least 44 px.

**Buddy setup (first run, `/setup/buddy`):** a live preview of the buddy, a Name text input, 6 colour swatches (`#4DA3FF`, `#3CC6B0`, `#9B8CFF`, `#FF8A5B`, `#F5C451`, `#FF6FA8`) and a "Looks good!" button. Meant to be handed to the child to choose.

**Tonight's homework (`/setup/session`):** a header with the weekday. One card per task with:
- a task `<select>` from the saved list,
- a remove (×) button,
- two steppers: **Levels** (1–4) and **Minutes per level**, pre-filled from the template defaults.

Below: an "Add task" button (dashed), an "Edit task list" link, and a primary **Start ready check** button.

**Task list / checklist / settings (`/setup/...`):** plain CRUD lists (reorder, rename, icon picker, archive). The settings page holds the fog rates, drain strength, fill cap, break lengths, grace period, break budget, buddy notes, device pairing code and PIN.

**Ready check (`/remote/ready`):** the title, a "Display live" dot, and the helper text "Ask him about each one, then tap it." Seven 58 px rows (label plus tick circle); tapping toggles, and the tick pops in with the same animation as the display. The bottom button reads "N to go", then becomes **Start homework** when everything is ticked. A small "Start anyway" link is the override.

**Live remote (`/remote`), one thumb, no navigation:**
1. **Header:** "Task 2 of 3 · Level 2 of 4" (13 px, grey), the task title (24 px), small level pips, and a "Display live" dot on the right.
2. **Big toggle** (fills the remaining height, 28 px radius; the whole area is one button):
   - On: `#1F4F86`, a pencil icon, "ON TASK", "Tap if he drifts".
   - Off: amber `#F5A524` with dark text, a cloud icon, "OFF TASK", "Tap when he is back".
   - Break: `#2A2450`, a cup icon, "BREAK 4:12", "Tap to end the break".
   - Inside the toggle, a small **fog meter** (label, %, 10 px bar).
   - Haptic feedback (`navigator.vibrate`) on every tap where supported.
3. **Two 96 px buttons:** **Break** (purple; opens a 3/5/10 picker; becomes "End break" / "+2 min" during a break) and **Level N done** (gold `#F5C451`; reads "Task done!" on the last level).
4. **Small row:** Undo · Next task · End (hold to confirm, ~1 s).
5. **Footer:** "Focused 34 min · Drifted 6 min · 85% on task". These figures are **never** shown on the display.

**End of session (`/remote/summary`):** per-task total time, time per level, focus %, drift minutes and breaks, plus a 14-day trend sparkline.

---

## 9. Design tokens

```
--bg-display     #0A0E14     --panel        #111823
--bg-remote      #0F141B     --card         #18202B
--border         #2E3B4D     --track        #1A2330
--text           #E8EEF5     --text-2       #C9D4E2     --text-3  #9AA7B8
--accent (focus) #4DA3FF     --accent-deep  #13263D
--drift (amber)  #F5A524     --gold         #F5C451
--break (purple) #8C7FE0     --break-deep   #2A2450
--live (teal)    #3CC6B0
font: Nunito; display title 48/800, notes 18/700; remote title 24–30/800
radii: blocks 18, cards 16–18, big toggle 28
```

Blue (focus) and amber (drift) differ in lightness as well as hue; keep it that way. Text contrast must be at least 4.5:1.

---

## 10. Milestones and acceptance criteria

**M0 — Scaffold.** Repo layout, Flask app factory, SocketIO, SQLAlchemy plus Alembic (SQLite locally, Postgres via `DATABASE_URL`), Vite + Vue + router, the PWA plugin, lint, and pytest/vitest running. Seed data loads. Add `render.yaml` and a first deploy to Render early, so the real phones can test over HTTPS from M1 onwards.

**M1 — Core loop.** Event append, replay to snapshot, `join` / `action` / `snapshot`, the remote's big toggle, and the display's Focused and Off states with fog extrapolation.
- A toggle on the phone shows on the display in under 500 ms via the hosted server (Taiwan to Singapore).
- Killing and reloading the display restores the exact fog value.
- The fog creeps in at the configured rate and clears 3× faster (checked with a fake clock in tests).

**M2 — Tasks, levels, map.** Session setup screen, task templates CRUD, level blocks with earned/shown fill and the dashed marker, the task map, level and task celebrations, the buddy component with poses and notes.
- The fill never passes the cap without a `level_done`.
- Finished levels and tasks never drain.
- Replay test vectors pass identically in Python and JS.

**M3 — Ready check, breaks, undo.** Checklist CRUD, ready-check flow on both screens, break picker, countdown, expiry, grace and auto-off, +2 min, optional budget, undo.
- Break expiry and grace work across a server restart.
- Undo after `level_done` restores the previous level and fill.

**M4 — Stats and polish.** End-of-session summary, 14-day trend, buddy setup, settings page, Wake Lock on the remote, presence dot, hold-to-confirm End, reconnect UX, burn-in shift, idle black screen.

**M5 — Production hardening.** Render Starter (Singapore) plus Neon in production; health check endpoint; Socket.IO reconnect tested across a redeploy (the display must recover by itself within 30 s); daily Neon backup or branch; `DEVICE_SETUP.md` covering Fully Kiosk on the Pixel (keep screen on, Wi-Fi stays on while sleeping, auto-reload, Android's 80% charge limit), Guided Access on the iPhone, and a smart-plug schedule for charging.

---

## 11. Testing

- `replay.py` is a pure function `(events, settings, now_ms) -> snapshot`. Test it thoroughly with an injected clock.
- Put shared JSON test vectors in `shared/test-vectors/` (an event list, a time T, the expected fog/earned/shown values). Run them in pytest *and* vitest, so the JS extrapolation and the Python replay can never disagree.
- Socket integration test: two test clients; one acts, both receive the same snapshot.
- Manual checklist per milestone on the real Pixel 6a in Fully Kiosk.

---

## 12. Deferred (keep in mind, don't build yet)

**Camera "peek"** (planned for phase 2–3): the display page captures the front camera with `getUserMedia` and streams peer-to-peer to the remote over WebRTC, using the hosted Socket.IO for signalling only plus a public STUN server. With both phones on the same Wi-Fi the video goes directly between them and never through Render. No TURN server; peeking from outside the home is out of scope.
- Stream only while the parent is peeking, at 480p and 10–15 fps; the 6a has a known battery overheating issue, so avoid continuous camera use.
- Never record.
- Show a small eye icon on the display while the parent is watching.
- No automatic off-task detection.
- Needs HTTPS (provided by Render).

**Other ideas:** child self-control (big buttons or push-to-talk voice using Whisper); suggested minutes per level from history (median + 30%); a ghost racer against past pace; i18n (Chinese UI strings), so keep all strings in one file from the start.

---

## 13. Working agreements for Claude Code

- Build milestone by milestone; stop at the end of each milestone with a short summary and how to test it.
- Keep `replay.py` pure and the single source of game logic. The frontend only extrapolates within the current mode.
- Don't add dependencies beyond the stack above without asking.
- Every rate and duration lives in settings, never hard-coded in components.
- Ask before changing any mechanic in §4.1. Those are product decisions, not implementation details.

---

## Appendix A — Reference markup and CSS

These come from the approved design sketches. Port them into Vue components and reuse the exact values. Plain HTML/CSS is shown; inline styles in the sketches have been turned into classes here.

### A.1 Tokens (`web/src/shared/tokens.css`)

```css
:root {
  --bg-display: #0A0E14;  --panel: #111823;
  --bg-remote: #0F141B;   --card: #18202B;
  --border: #2E3B4D;      --track: #1A2330;  --track-2: #232D3B;
  --text: #E8EEF5;        --text-2: #C9D4E2; --text-3: #9AA7B8; --text-4: #6F7E92;
  --accent: #4DA3FF;      --accent-deep: #13263D; --accent-ink: #06233F;
  --drift: #F5A524;       --drift-ink: #2B1E00;   --drift-soft: #F5C26B;
  --gold: #F5C451;        --gold-ink: #2B1E00;
  --break: #8C7FE0;       --break-deep: #2A2450;  --break-soft: #D8D2FF;
  --live: #3CC6B0;        --toggle-on: #1F4F86;
  --font: 'Nunito', system-ui, sans-serif;
  --t-drain: 3s;          --t-recover: 1.5s;
}
body { margin: 0; font-family: var(--font); color: var(--text); }
```

### A.2 Display layout

```html
<div class="display">                 <!-- 915×412 -->
  <aside class="buddy-panel">
    <BuddySvg :pose="pose" :color="buddy.color" />
    <div class="buddy-note">{{ note }}</div>
  </aside>
  <main class="quest">
    <h1 class="task-title">Chinese vocab</h1>
    <div class="levels">…level blocks…</div>
    <TaskMap … />
    <div class="fog" :style="{ opacity: fog }" aria-hidden="true"></div>
  </main>
</div>
```

```css
.display { width: 915px; height: 412px; box-sizing: border-box; padding: 28px;
  display: flex; gap: 28px; background: var(--bg-display); border-radius: 24px;
  overflow: hidden; pointer-events: none; }
.display.is-off { box-shadow: inset 0 0 0 3px var(--drift); }
.buddy-panel { width: 290px; flex-shrink: 0; background: var(--panel); border-radius: 24px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; }
.buddy-note { font-size: 18px; font-weight: 700; color: var(--text-2); }
.display.is-off .buddy-note { color: var(--drift-soft); }
.quest { flex: 1; min-width: 0; position: relative;
  display: flex; flex-direction: column; justify-content: center; gap: 40px; }
.task-title { margin: 0; font-size: 48px; font-weight: 800; letter-spacing: -0.5px; }
```

### A.3 Level blocks with fill and dashed marker

```html
<div class="levels">
  <div class="level done"></div>
  <div class="level current">
    <div class="level-fill" :style="{ width: shown * 100 + '%' }"></div>
    <div class="level-mark" :style="{ left: earned * 100 + '%' }"></div>
  </div>
  <div class="level"></div>
  <div class="level"></div>
</div>
```

```css
.levels { display: flex; gap: 12px; }
.level { flex: 1; height: 72px; border-radius: 18px; background: var(--track);
  position: relative; overflow: hidden; box-sizing: border-box; }
.level.done { background: var(--accent); }
.level.current { border: 4px solid var(--accent); background: var(--accent-deep); }
.display.is-off .level.current { border-color: var(--drift); }
.level.gold { background: var(--gold); box-shadow: 0 0 0 5px rgba(245,196,81,.3); }
.level-fill { position: absolute; inset: 0 auto 0 0; background: var(--accent);
  transition: width var(--t-drain) ease; }
.is-recovering .level-fill { transition-duration: var(--t-recover);
  box-shadow: 6px 0 14px rgba(169,210,255,.85); }
.level-mark { position: absolute; top: 8px; bottom: 8px; width: 0;
  border-left: 3px dashed var(--text-2); }
```

Hide `.level-mark` when `shown >= earned - 0.01`.

### A.4 Fog overlay

```css
.fog { position: absolute; inset: -28px -28px -28px -14px; pointer-events: none;
  transition: opacity var(--t-drain) ease;
  background:
    radial-gradient(ellipse 60% 70% at 70% 45%, rgba(176,186,200,.55), rgba(176,186,200,0) 70%),
    radial-gradient(ellipse 55% 60% at 25% 65%, rgba(150,160,176,.50), rgba(150,160,176,0) 70%),
    radial-gradient(ellipse 50% 50% at 50% 20%, rgba(190,198,210,.40), rgba(190,198,210,0) 70%);
  backdrop-filter: blur(5px); -webkit-backdrop-filter: blur(5px); }
.is-recovering .fog { transition-duration: var(--t-recover); }
```

Optional: drift the gradient positions very slowly (a 60 s alternating keyframe) so the fog feels alive. Pause that animation while `fog < 0.05`.

### A.5 Task map

```css
.map { height: 64px; display: flex; align-items: center; }
.map-node { flex-shrink: 0; border-radius: 50%; box-sizing: border-box;
  display: flex; align-items: center; justify-content: center;
  width: 40px; height: 40px; background: var(--track); color: var(--text-4); }
.map-node.done { background: var(--accent); color: var(--accent-ink); }
.map-node.current { width: 58px; height: 58px; border: 4px solid var(--accent);
  background: var(--accent-deep); color: var(--accent);
  box-shadow: 0 0 0 6px rgba(77,163,255,.18); }
.display.is-off .map-node.current { border-color: var(--drift); color: var(--drift);
  box-shadow: 0 0 0 6px rgba(245,165,36,.18); }
.map-node.next { border: 4px dashed var(--break); color: var(--break);
  box-shadow: 0 0 0 6px rgba(140,127,224,.18); }
.map-link { flex: 1; min-width: 12px; height: 0; margin: 0 6px; border-top: 4px dashed #2A3646; }
.map-link.done { border-top: 6px solid var(--accent); border-radius: 3px; }
```

Icons are inline stroke SVGs, 24×24 viewBox, `stroke="currentColor"`, `stroke-width="2.4"`, round caps and joins (20 px inside a waiting node, 26 px inside the current node):

```html
<!-- math -->  <path d="M7 4v6M4 7h6"/><path d="M14 7h6"/><path d="M4.5 15.5l5 5M9.5 15.5l-5 5"/><path d="M14 16h6M14 20h6"/>
<!-- pen -->   <path d="M16 3l5 5L9 20H4v-5z"/><path d="M13 6l5 5"/>
<!-- book -->  <path d="M3 5c3-1.5 6-1.5 9 0v15c-3-1.5-6-1.5-9 0z"/><path d="M21 5c-3-1.5-6-1.5-9 0v15c3-1.5 6-1.5 9 0z"/>
<!-- list -->  <path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1.2"/><circle cx="4.5" cy="12" r="1.2"/><circle cx="4.5" cy="18" r="1.2"/>
<!-- star (filled gold at finish) --> <path d="M12 2.5l2.9 6 6.6.8-4.9 4.6 1.3 6.5L12 17.2l-5.9 3.2 1.3-6.5L2.5 9.3l6.6-.8z"/>
<!-- tick inside done node, stroke #06233F width 3 --> <path d="M5 12.5l4.5 4.5L19 7.5"/>
<!-- checklist: door --> <rect x="5" y="3" width="14" height="18" rx="1"/><circle cx="15" cy="12" r="1"/>
<!-- water -->  <path d="M6 4h12l-1.5 16h-9z"/><path d="M7 9h10"/>
<!-- tissue --> <rect x="3" y="11" width="18" height="9" rx="1"/><path d="M9 11c0-3 1.5-5 3-7 1.5 2 3 4 3 7"/>
<!-- pencil --> <path d="M16 3l5 5L9 20H4v-5z"/><path d="M13 6l5 5"/>
<!-- eraser --> <path d="M8 20l-5-5 10-10 8 8-7 7z"/><path d="M8 10l6 6"/>
<!-- ruler -->  <rect x="2" y="8" width="20" height="8" rx="1"/><path d="M6 8v3M10 8v4M14 8v3M18 8v4"/>
<!-- desk -->   <path d="M2 9h20"/><path d="M4 9v11M20 9v11"/><rect x="8" y="4" width="8" height="5" rx="1"/>
```

### A.6 Tick pop (ready check, both screens)

```css
@keyframes pop { 0% { transform: scale(.2); opacity: 0 }
                 60% { transform: scale(1.25); opacity: 1 }
                 100% { transform: scale(1) } }
.tick-enter { animation: pop .35s ease-out; }
```

```html
<svg width="30" height="30" viewBox="0 0 24 24" class="tick-enter">
  <circle cx="12" cy="12" r="11" fill="#4DA3FF"/>
  <path d="M7 12.5l3.2 3.2L17 9" stroke="#06233F" stroke-width="2.6" fill="none"
        stroke-linecap="round" stroke-linejoin="round"/>
</svg>
<!-- not done: --> <circle cx="12" cy="12" r="10" fill="none" stroke="#3A4A60" stroke-width="2.5"/>
```

### A.7 Buddy SVG (`BuddySvg.vue`, 200×200 viewBox, `C` = buddy colour)

Shared base for every pose:

```html
<rect x="0" y="150" width="200" height="10" rx="5" fill="#2A3646"/>        <!-- desk -->
<ellipse cx="100" cy="108" rx="56" ry="50" fill="C"/>                      <!-- body -->
<ellipse cx="100" cy="125" rx="30" ry="20" fill="#FFF" opacity=".18"/>     <!-- belly -->
```

Pose layers:

```html
<!-- working (focused) -->
<circle cx="80" cy="98" r="10" fill="#FFF"/><circle cx="120" cy="98" r="10" fill="#FFF"/>
<circle cx="82" cy="102" r="4.5" fill="#0A0E14"/><circle cx="122" cy="102" r="4.5" fill="#0A0E14"/>
<rect x="58" y="140" width="84" height="12" rx="2" fill="#E8EEF5"/>
<line x1="66" y1="146" x2="104" y2="146" stroke="#9AA7B8" stroke-width="2"/>
<line x1="128" y1="146" x2="148" y2="118" stroke="#F5C451" stroke-width="7" stroke-linecap="round"/>
<circle cx="148" cy="126" r="8" fill="C"/>                                 <!-- hand -->

<!-- waiting (off task): body colour darkened (~#3A6596 for blue); no belly highlight -->
<circle cx="150" cy="40" r="20" fill="#2A3646"/><circle cx="128" cy="66" r="7" fill="#2A3646"/>
<circle cx="140" cy="40" r="3.5" fill="#C9D4E2"/><circle cx="150" cy="40" r="3.5" fill="#C9D4E2"/><circle cx="160" cy="40" r="3.5" fill="#C9D4E2"/>
<circle cx="80" cy="98" r="10" fill="#FFF"/><circle cx="120" cy="98" r="10" fill="#FFF"/>
<circle cx="82" cy="93" r="4.5" fill="#0A0E14"/><circle cx="122" cy="93" r="4.5" fill="#0A0E14"/>   <!-- eyes up -->
<line x1="84" y1="128" x2="116" y2="128" stroke="#0A0E14" stroke-width="3" stroke-linecap="round"/>
<rect x="58" y="140" width="84" height="12" rx="2" fill="#C9D4E2"/>
<line x1="150" y1="147" x2="186" y2="147" stroke="#F5C451" stroke-width="7" stroke-linecap="round"/> <!-- pencil down -->

<!-- determined (recovering) = working + brows -->
<line x1="68" y1="82" x2="90" y2="87" stroke="#0A0E14" stroke-width="3.5" stroke-linecap="round"/>
<line x1="132" y1="82" x2="110" y2="87" stroke="#0A0E14" stroke-width="3.5" stroke-linecap="round"/>

<!-- cheering (level/task/session complete): arms drawn BEFORE the body -->
<line x1="52" y1="96" x2="26" y2="52" stroke="C" stroke-width="12" stroke-linecap="round"/>
<line x1="148" y1="96" x2="174" y2="52" stroke="C" stroke-width="12" stroke-linecap="round"/>
<path d="M70 100 Q80 88 90 100" stroke="#0A0E14" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M110 100 Q120 88 130 100" stroke="#0A0E14" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M84 118 Q100 134 116 118" stroke="#0A0E14" stroke-width="4" fill="none" stroke-linecap="round"/>

<!-- resting (break): body #8C7FE0, centred at cx=96 -->
<path d="M68 100 Q76 106 86 100" stroke="#0A0E14" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M106 100 Q114 106 124 100" stroke="#0A0E14" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M86 122 Q96 128 106 122" stroke="#0A0E14" stroke-width="3" fill="none" stroke-linecap="round"/>
<rect x="150" y="116" width="26" height="34" rx="4" fill="#C9D4E2"/><rect x="153" y="126" width="20" height="20" rx="2" fill="#7DBBFF"/>

<!-- clipboard (ready check): body at cy=104; eyes at cy=88/92 -->
<rect x="72" y="108" width="56" height="44" rx="5" fill="#C9A06B"/>
<rect x="77" y="114" width="46" height="34" rx="2" fill="#F4F1EA"/>
<rect x="90" y="104" width="20" height="8" rx="2" fill="#6F7E92"/>
<!-- plus 2 small green ticks and lines on the paper -->
```

Poses not drawn yet (design them in the same style): **standing up** (break over) and **session complete** (cheering plus a gold star above the head). Body colour variants: for "waiting", darken the buddy colour by about 25% and reduce its saturation; for "resting", always use the break purple.

### A.8 Remote: big toggle

```css
.toggle { flex: 1; min-height: 0; width: 100%; border: none; border-radius: 28px; font: inherit;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
  transition: background .25s ease; }
.toggle.on    { background: var(--toggle-on); color: var(--text); }
.toggle.off   { background: var(--drift);     color: var(--drift-ink); }
.toggle.break { background: var(--break-deep); color: var(--text); }
.toggle-title { font-size: 38px; font-weight: 900; letter-spacing: 1px; }
.toggle-sub   { font-size: 17px; font-weight: 700; opacity: .85; }
.fog-meter    { width: 70%; height: 10px; border-radius: 5px; background: rgba(0,0,0,.25); overflow: hidden; }
.big-btn      { height: 96px; border-radius: 22px; border: none; font: inherit; font-size: 20px; font-weight: 800; }
.big-btn.break { background: var(--break-deep); color: var(--break-soft); }
.big-btn.level { background: var(--gold); color: var(--gold-ink); }
.small-btn    { height: 48px; border-radius: 14px; border: 1px solid var(--border);
  background: transparent; color: var(--text-2); font: inherit; font-size: 15px; font-weight: 800; }
```