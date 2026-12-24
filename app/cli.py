"""Flask CLI: `flask create-adult`, `flask seed`, `flask set-parent-pin`."""
from __future__ import annotations

import json
from pathlib import Path

import click
from flask import Flask
from werkzeug.security import generate_password_hash

from . import audio
from .config import ROOT
from .content_io import clean_reading, create_set, set_out
from .extensions import db
from .models import Adult, CharOverride, Deck, DeckAssignment, DeckSet, Group, Student, VocabSet
from .security import hash_device_pin

# Known differences between Make Me a Hanzi (mainland rules) and Taiwan MOE stroke order (CLAUDE.md §6).
TAIWAN_NOTICES = {
    "隨": "左邊的「阝」在臺灣寫三畫（這裡的筆順資料是兩畫）。Left 阝 is 3 strokes in Taiwan (2 in this data). Follow the textbook.",
    "著": "上面的「艹」在臺灣寫四畫（這裡是三畫）。The grass radical is 4 strokes in Taiwan (3 in this data). Follow the textbook.",
    "成": "「成」的筆順在臺灣可能不同，請以課本為準。Stroke order for 成 may differ in Taiwan. Follow the textbook.",
    "陽": "左邊的「阝」在臺灣寫三畫（這裡的筆順資料是兩畫）。Left 阝 is 3 strokes in Taiwan (2 in this data). Follow the textbook.",
    "近": "「辶」在臺灣寫四畫（這裡的筆順資料是三畫）。辶 is 4 strokes in Taiwan (3 in this data). Follow the textbook.",
    "遠": "「辶」在臺灣寫四畫（這裡的筆順資料是三畫）。辶 is 4 strokes in Taiwan (3 in this data). Follow the textbook.",
}


def english_set(raw: dict) -> dict:
    """English seed format → set payload. `words` is [{word, zh, ...}]: zh (the Chinese word it was
    taken from) becomes the meaning; other fields (char, level) are notes for the adult."""
    return {"lang": "en", "title": raw.get("title"), "unit": raw.get("unit"), "reading": raw.get("reading"),
            "items": [{"char": w["word"], "meaning": w.get("zh", "")} for w in raw.get("words", [])]}


def japanese_set(raw: dict) -> dict:
    """Japanese seed format → set payload: items [{char, reading, meaning}], story with 漢字{よみ}."""
    return {"lang": "ja", "title": raw.get("title"), "unit": raw.get("unit"), "reading": raw.get("reading"),
            "items": [{"char": i["char"], "zhuyin": i.get("reading", ""), "meaning": i.get("meaning", "")}
                      for i in raw.get("items", [])]}


def register_cli(app: Flask) -> None:
    @app.cli.command("create-adult")
    @click.argument("email")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    @click.option("--role", type=click.Choice(["parent", "teacher"]), default="parent")
    def create_adult(email: str, password: str, role: str):
        """Create a parent/teacher account."""
        email = email.strip().lower()
        if Adult.query.filter_by(email=email).first():
            raise click.ClickException("That email already exists.")
        db.session.add(Adult(email=email, password_hash=generate_password_hash(password), role=role))
        db.session.commit()
        click.echo(f"Created {role} {email}")

    @app.cli.command("set-login")
    @click.argument("email")
    @click.option("--new-email", default=None, help="Change the sign-in email to this.")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def set_login(email: str, new_email: str | None, password: str):
        """Change an adult's sign-in email and/or password. Signed-in devices stay signed in."""
        adult = Adult.query.filter_by(email=email.strip().lower()).first()
        if not adult:
            raise click.ClickException("Unknown email.")
        if new_email:
            new_email = new_email.strip().lower()
            if "@" not in new_email:
                raise click.ClickException("That is not an email.")
            if Adult.query.filter(Adult.email == new_email, Adult.id != adult.id).first():
                raise click.ClickException("That email is already used by another account.")
            adult.email = new_email
        if password:
            adult.password_hash = generate_password_hash(password)
        db.session.commit()
        click.echo(f"Sign in as {adult.email} now.")

    @app.cli.command("set-parent-pin")
    @click.argument("email")
    @click.argument("pin")
    def set_parent_pin(email: str, pin: str):
        """Set the 4-digit parent PIN that guards settings on the child's iPad."""
        adult = Adult.query.filter_by(email=email.strip().lower()).first()
        if not adult or len(pin) != 4 or not pin.isdigit():
            raise click.ClickException("Unknown email or PIN is not 4 digits.")
        adult.parent_pin_hash = hash_device_pin(pin)
        db.session.commit()
        click.echo("Parent PIN set.")

    @app.cli.command("seed")
    @click.argument("email")
    @click.option("--file", "path", default=str(ROOT / "seed" / "sets.json"), show_default=True)
    @click.option("--student", "nickname", default=None,
                  help="Also create a group + student with this nickname, and a deck of the seeded sets.")
    @click.option("--readings", "readings_path", default=str(ROOT / "seed" / "private" / "readings.json"),
                  show_default=True,
                  help="Lesson texts (課文) keyed by set title; git-ignored because they are copyrighted.")
    @click.option("--english", "english_path", default=str(ROOT / "seed" / "private" / "english.json"),
                  show_default=True,
                  help="English spelling sets with their story (adapted from lesson texts, so git-ignored).")
    @click.option("--japanese", "japanese_path", default=str(ROOT / "seed" / "private" / "japanese.json"),
                  show_default=True, help="Japanese sets with their story (adapted, so git-ignored).")
    def seed(email: str, path: str, nickname: str | None, readings_path: str, english_path: str,
             japanese_path: str):
        """Load vocabulary sets from seed JSON for an existing adult (skips titles that already exist).
        Lesson texts from the private readings file are added to matching sets that have none yet.
        English and Japanese sets from the private files go into their own decks
        ("English spelling", "日本語")."""
        adult = Adult.query.filter_by(email=email.strip().lower()).first()
        if not adult:
            raise click.ClickException("Create the adult first: flask create-adult EMAIL")
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        rp = Path(readings_path)
        readings = json.loads(rp.read_text(encoding="utf-8")).get("readings", {}) if rp.exists() else {}
        sets = []
        for raw in data.get("sets", []):
            existing = VocabSet.query.filter_by(owner_id=adult.id, title=raw.get("title")).first()
            if existing:
                click.echo(f"skip  {raw.get('title')} (exists)")
                sets.append(existing)
            else:
                existing = create_set(adult.id, raw)
                db.session.flush()
                sets.append(existing)
                click.echo(f"added {existing.title}: {len(existing.items)} characters")
            if existing.title in readings and not existing.reading:
                existing.reading = clean_reading(readings[existing.title])
                click.echo(f"      + 課文 {existing.reading['title']}: {len(existing.reading['paragraphs'])} paragraphs")

        extra = {}  # deck title -> sets
        for deck_title, file_path, convert in (("English spelling", english_path, english_set),
                                               ("日本語", japanese_path, japanese_set)):
            fp = Path(file_path)
            for raw in json.loads(fp.read_text(encoding="utf-8-sig")).get("sets", []) if fp.exists() else []:
                existing = VocabSet.query.filter_by(owner_id=adult.id, title=raw.get("title")).first()
                if existing:
                    click.echo(f"skip  {raw.get('title')} (exists)")
                else:
                    existing = create_set(adult.id, convert(raw))
                    db.session.flush()
                    click.echo(f"added {existing.title}: {len(existing.items)} items"
                               + (f", story {len(existing.reading['paragraphs'])} paragraphs" if existing.reading else ""))
                extra.setdefault(deck_title, []).append(existing)

        for char, note in TAIWAN_NOTICES.items():
            if not db.session.get(CharOverride, char):
                db.session.add(CharOverride(char=char, note=note))

        if nickname:
            group = Group.query.filter_by(owner_id=adult.id).first() or Group(owner_id=adult.id, name="我的家")
            db.session.add(group)
            db.session.flush()
            student = Student.query.filter_by(group_id=group.id, nickname=nickname).first()
            if not student:
                student = Student(group_id=group.id, nickname=nickname, avatar="🐼")
                db.session.add(student)
            deck = Deck.query.filter_by(owner_id=adult.id, title="生字練習").first()
            if not deck:
                deck = Deck(owner_id=adult.id, title="生字練習")
                deck.deck_sets = [DeckSet(set_id=s.id, sort=n) for n, s in enumerate(sets)]
                deck.assignments = [DeckAssignment(group_id=group.id)]
                db.session.add(deck)
            for deck_title, extra_sets in extra.items():
                x_deck = Deck.query.filter_by(owner_id=adult.id, title=deck_title).first()
                if not x_deck:
                    x_deck = Deck(owner_id=adult.id, title=deck_title)
                    x_deck.assignments = [DeckAssignment(group_id=group.id)]
                    db.session.add(x_deck)
                have = {ds.set_id for ds in x_deck.deck_sets}
                for s in extra_sets:
                    if s.id not in have:
                        x_deck.deck_sets.append(DeckSet(set_id=s.id, sort=len(x_deck.deck_sets)))
            db.session.commit()
            click.echo(f"group '{group.name}' join code {group.join_code}")
            click.echo(f"student login link: /api/auth/student/{student.login_token}")
        db.session.commit()

    @app.cli.group("strokes")
    def strokes_group():
        """Taiwan-textbook fixes to stroke data (char_overrides). See app/stroke_adjust.py."""

    @strokes_group.command("adjust")
    @click.argument("char")
    @click.option("--rotate", "rotations", multiple=True, metavar="N:DEG",
                  help="Rotate stroke N (1-based) by DEG degrees about its start: + right end up, - down.")
    @click.option("--order", default=None, metavar="N,N,...",
                  help="Textbook stroke order as standard stroke numbers, e.g. 1,3,2,4 (applied after --rotate).")
    @click.option("--note", default=None, help="Notice shown with the character (optional).")
    @click.option("--preview", "preview_path", default=None, help="Write a before/after SVG here.")
    @click.option("--save/--no-save", default=True, help="--no-save: preview only.")
    def strokes_adjust(char: str, rotations: tuple[str, ...], order: str | None, note: str | None,
                       preview_path: str | None, save: bool):
        """Start from the standard data for CHAR, rotate the given strokes and/or reorder them, e.g.
        `flask strokes adjust 腳 --rotate 3:-30 --rotate 4:30` (⺼: 點 then 挑) or
        `flask strokes adjust 升 --order 1,3,2,4` (Taiwan: 撇 撇 橫 豎)."""
        from .stroke_adjust import preview_svg, reorder_strokes, rotate_strokes
        from .strokes import _load_file
        base = _load_file(str(app.config["STROKE_DATA_DIR"]), char)
        if not base:
            raise click.ClickException(f"No stroke data for {char!r}.")
        try:
            angles = {int(n): float(d) for n, d in (r.split(":") for r in rotations)}
            data = rotate_strokes(base, angles)
            new_order = [int(n) for n in order.split(",")] if order else None
            if new_order:
                data = reorder_strokes(data, new_order)
        except ValueError as e:
            raise click.ClickException(str(e))
        if not angles and not new_order:
            raise click.ClickException("Give --rotate and/or --order.")
        if preview_path:
            moved = {i + 1 for i, n in enumerate(new_order or []) if n != i + 1}
            Path(preview_path).write_text(preview_svg(base, data, set(angles) | moved, char), encoding="utf-8")
            click.echo(f"preview: {preview_path}")
        if save:
            o = db.session.get(CharOverride, char) or CharOverride(char=char)
            o.data = data
            if note is not None:
                o.note = note or None
            db.session.add(o)
            db.session.commit()
            done = [f"stroke {n} {d:+g}°" for n, d in angles.items()]
            if new_order:
                done.append("order " + ",".join(map(str, new_order)))
            click.echo(f"saved override for {char}: " + ", ".join(done))

    @strokes_group.command("reset")
    @click.argument("char")
    def strokes_reset(char: str):
        """Back to the standard stroke data for CHAR (keeps any notice)."""
        o = db.session.get(CharOverride, char)
        if not o or not o.data:
            raise click.ClickException(f"{char} has no stroke override.")
        o.data = None
        if not o.note:
            db.session.delete(o)
        db.session.commit()
        click.echo(f"{char}: standard stroke data again.")

    @app.cli.group("audio")
    def audio_group():
        """Recorded read-aloud clips (ElevenLabs). Needs ELEVENLABS_API_KEY and a voice per language:
        ELEVENLABS_VOICE_EN, ELEVENLABS_VOICE_ZH, ELEVENLABS_VOICE_JA (see `flask audio voices`)."""

    @audio_group.command("voices")
    def audio_voices():
        """List the ElevenLabs voices on the account (id, name, labels)."""
        for v in audio.list_voices():
            labels = ", ".join(f"{k}={x}" for k, x in (v.get("labels") or {}).items())
            click.echo(f"{v['voice_id']}  {v['name']}  [{v.get('category', '')}] {labels}")

    @audio_group.command("make")
    @click.argument("set_ids", nargs=-1, type=int)
    @click.option("--all", "all_sets", is_flag=True, help="Every set (of LANG, if given).")
    @click.option("--lang", type=click.Choice(["zh", "en", "ja"]), default=None)
    @click.option("--voice", default=None, help="Voice id for this run (else ELEVENLABS_VOICE_<LANG>).")
    @click.option("--kind", type=click.Choice(["word", "para"]), default=None,
                  help="Only single words/phrases, or only whole paragraphs.")
    @click.option("--dry-run", is_flag=True, help="Show what would be recorded and its size; call nothing.")
    def audio_make(set_ids: tuple[int, ...], all_sets: bool, lang: str | None, voice: str | None,
                   kind: str | None, dry_run: bool):
        """Record the clips sets need (only texts not recorded yet with this voice)."""
        q = VocabSet.query.order_by(VocabSet.id)
        if lang:
            q = q.filter(VocabSet.lang == lang)
        if set_ids:
            q = q.filter(VocabSet.id.in_(set_ids))
        elif not all_sets:
            for s in q.all():
                click.echo(f"{s.id:>4}  {s.lang or 'zh'}  {s.title}  ({len(s.audio or {})} clips)")
            click.echo("Give set ids, or --all.")
            return
        sets = q.all()
        texts = audio.texts_for([set_out(s) for s in sets])
        model = audio.model_name()
        total_chars = made = 0
        for s in sets:
            slang = s.lang or "zh"
            v = voice or audio.voice_for(slang)
            if not v:
                click.echo(f"skip  {s.title}: set ELEVENLABS_VOICE_{slang.upper()} or pass --voice")
                continue
            wanted = [t for t in texts.get(s.id, []) if not kind or t["kind"] == kind]
            have = dict(s.audio or {})
            todo = [t for t in wanted if have.get(t["text"]) != audio.clip_id(slang, t["text"], v, model)]
            chars = sum(len(t["text"]) for t in todo)
            click.echo(f"{s.title}: {len(wanted)} texts, {len(todo)} to record ({chars} characters)")
            if dry_run:
                for t in todo[:12]:
                    click.echo(f"      {t['kind']:<4} {t['text'][:60]}")
                if len(todo) > 12:
                    click.echo(f"      … and {len(todo) - 12} more")
                total_chars += chars
                continue
            for n, t in enumerate(todo, 1):
                cid = audio.clip_id(slang, t["text"], v, model)
                try:
                    if not audio.clip_exists(cid):
                        audio.store_clip(cid, audio.synthesize(t["text"], v, model))
                        total_chars += len(t["text"])
                        made += 1
                except Exception as e:  # keep what was recorded so far; rerun picks up the rest
                    click.echo(f"      failed on {t['text'][:40]!r}: {e}")
                    break
                have[t["text"]] = cid
                if n % 10 == 0:
                    click.echo(f"      {n}/{len(todo)}")
            # Keep only texts the set still uses (edited stories drop their old clips).
            keep = {t["text"] for t in texts.get(s.id, [])}
            s.audio = {k: x for k, x in have.items() if k in keep}
            db.session.commit()
        click.echo(f"Would record {total_chars} characters." if dry_run
                   else f"Recorded {made} new clips ({total_chars} characters).")
