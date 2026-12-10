# 生字練習 — Writing Practice

Offline-first PWA for practising Traditional Chinese characters on an iPad with an Apple Pencil
(看 Watch · 描 Trace · 寫 Write), with a parent/teacher site for sets, decks, settings and progress.
Design brief: [CLAUDE.md](CLAUDE.md). Decisions: [docs/decisions.md](docs/decisions.md).

## Layout

```
app/                Flask app (factory in app/__init__.py)
  api/              JSON API blueprints: auth, groups, content, student (bundle/attempts), progress, scans
  models.py         SQLAlchemy models (CLAUDE.md §4)
  cli.py            flask create-adult | set-parent-pin | seed
migrations/         Alembic (Flask-Migrate)
frontend/           Vue 3 + Vite + vite-plugin-pwa; built into frontend/dist and served by Flask
  src/components/   WritingBoard, WordBoard, ModeSteps, StarBar, Zhuyin, SettingsForm, PIN pads
  src/lib/offline.js  IndexedDB bundle + attempts outbox + sync
seed/sets.json      first two vocabulary sets
tests/              pytest API tests (in-memory SQLite)
prototype/          original single-file prototype
```

## Run locally

Needs Python 3.12 (3.10+ works) and **Node 20+** (Vite 5 does not run on Node 14).

```sh
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # (bin/ on macOS/Linux)
cd frontend && npm install && npm run build && cd ..

# Use local SQLite instead of Neon while developing (do NOT use an empty value:
# PowerShell's $env:DATABASE_URL="" deletes the variable and .env's Neon URL is used):
set DATABASE_URL=sqlite      # PowerShell: $env:DATABASE_URL="sqlite"
set FLASK_APP=wsgi
flask db upgrade
flask create-adult you@example.com
flask set-parent-pin you@example.com 1234
flask seed you@example.com --student 小寶     # loads seed/sets.json, makes a group, child and deck
flask run
```

Open http://127.0.0.1:5000/admin/login. The `seed` command prints the child's login link
(`/api/auth/student/<token>`). For frontend work, run `npm run dev` in `frontend/` (it proxies `/api` to Flask).

Tests: `pip install pytest && python -m pytest`.

## Deploy (Render + Neon)

1. In the existing Neon project create a **new database** (e.g. `shengzi`). Set `DATABASE_URL` to it;
   the current `.env` value points at the shared default `neondb`.
2. Push this folder as its own Git repo and create the service from `render.yaml`.
   Set `DATABASE_URL`, and optionally `S3_BUCKET`/`AWS_*` and `ANTHROPIC_API_KEY` (needed for scans) and
   `OPENAI_API_KEY` (meanings for words not in the built-in CC-CEDICT dictionary; `OPENAI_MODEL` optional).
3. The start command runs `flask db upgrade`. Then in the Render shell run `flask create-adult …`.

## Using it on the iPad

1. Parent site → **Children** → add a child → **QR login**. Scan it with the iPad camera, open in Safari.
2. **Share → Add to Home Screen**, then open the app from the Home Screen. Home Screen apps keep their
   storage far more reliably than Safari tabs. If the Home Screen app asks who you are, enter the
   class **join code** and tap the avatar.
3. Home shows **Ready offline ✓** once the practice bundle and app are cached. Stars sync when back online.
4. **⚙ Parent** on the child's home screen opens settings behind the parent PIN.

## Homework Quest (focus display)

Parent site → **Homework Quest** (`/quest`). Spec: [focusMode.MD](focusMode.MD).

1. **Setup** (`/quest/setup`): pick tonight's tasks. A "Chinese vocab" task takes a 生字 set and
   splits its characters into the levels. Copy the **Display** link and open it on the screen above the
   desk (no login; on a computer press F11 for full screen).
2. **Remote** (`/quest`, on your phone): Start, then tap the big button when he drifts and again when
   he's back. Fog rolls in on the display while he's off task. Tap **Level done** when the rows are written.
3. Live updates use Socket.IO, so production must run **one** gunicorn worker. On Render, set the start
   command in the dashboard (edits to render.yaml are not applied there):
   `flask db upgrade && gunicorn wsgi:app --workers 1 --threads 50 --timeout 120`

With `npm run dev`, start Flask with `SOCKETIO_CORS_ORIGINS=http://localhost:5173` (the dev proxy
forwards `/socket.io`). Tests: `python -m pytest` and `cd frontend && npm test`.
