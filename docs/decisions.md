# Design decisions

Newest last. See CLAUDE.md for the original brief.

## 2026-12-07 — first build

- **Flask-SQLAlchemy + Flask-Migrate** wrap SQLAlchemy 2.x and Alembic. JSON columns are `JSON` with a
  `JSONB` variant on Postgres; attempt ids use the portable `Uuid` type. Local dev and tests run on
  SQLite (`DATABASE_URL` empty or unset); production uses Neon Postgres via psycopg 3.
- **Local Neon untouched.** `.env`'s `DATABASE_URL` points at the Neon project's default `neondb`.
  Per the brief, create a separate database (e.g. `shengzi`) in that project and point `DATABASE_URL`
  at it before running `flask db upgrade`.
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
