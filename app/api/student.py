"""Offline bundle for the signed-in student, and idempotent attempt sync (CLAUDE.md §5)."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from flask import Blueprint, abort, jsonify, request
from sqlalchemy import func

from ..content_io import set_out
from ..extensions import db
from ..models import Attempt, CharOverride, Deck, DeckAssignment, Student
from ..security import current_student, student_required
from ..strokes import stroke_data_many, stroke_data_many_ja
from .auth import student_json
from .groups import settings_of
from .util import body

bp = Blueprint("student", __name__)


def best_stars(student_id: int) -> dict[str, dict[str, int]]:
    """{'item:12': {'trace': 1, 'write': 3}, 'word:40': {...}} — best stars per target and mode."""
    rows = (db.session.query(Attempt.target_type, Attempt.target_id, Attempt.mode, func.max(Attempt.stars))
            .filter(Attempt.student_id == student_id)
            .group_by(Attempt.target_type, Attempt.target_id, Attempt.mode).all())
    out: dict[str, dict[str, int]] = {}
    for ttype, tid, mode, stars in rows:
        out.setdefault(f"{ttype}:{tid}", {})[mode] = stars or 0
    return out


def build_bundle(student: Student) -> dict:
    decks = (Deck.query.join(DeckAssignment, DeckAssignment.deck_id == Deck.id)
             .filter(DeckAssignment.group_id == student.group_id).order_by(Deck.test_date, Deck.id).all())
    sets, deck_list = {}, []
    for d in decks:
        deck_list.append({"id": d.id, "title": d.title,
                          "test_date": d.test_date.isoformat() if d.test_date else None,
                          "set_ids": [ds.set_id for ds in d.deck_sets]})
        for ds in d.deck_sets:
            if ds.set_id not in sets:
                sets[ds.set_id] = set_out(ds.set)
    chars = {c for s in sets.values() if s["lang"] == "zh"
             for i in s["items"] for c in [i["char"], *"".join(w["word"] for w in i["words"])]}
    notices = {o.char: o.note for o in CharOverride.query.filter(CharOverride.char.in_(chars)).all() if o.note}
    content = {
        "student": student_json(student),
        "settings": settings_of(student),
        "parent_pin_hash": student.group.owner.parent_pin_hash,
        "decks": deck_list,
        "sets": list(sets.values()),
        "notices": notices,
        "strokes": stroke_data_many(chars),
        # Japanese sets use their own stroke data (same code point, different order: 王 田 馬).
        "strokes_ja": stroke_data_many_ja({c for s in sets.values() if s["lang"] == "ja"
                                           for i in s["items"] for c in i["char"]}),
    }
    version = hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)
                             .encode()).hexdigest()[:20]
    return {"version": version, **content}


@bp.get("/bundle")
@student_required
def bundle():
    s = current_student()
    data = build_bundle(s)
    etag = data["version"]
    best = best_stars(s.id)
    best_tag = hashlib.sha256(json.dumps(best, sort_keys=True).encode()).hexdigest()[:8]
    full_tag = f'"{etag}-{best_tag}"'
    if request.headers.get("If-None-Match") == full_tag:
        return "", 304
    resp = jsonify({**data, "best": best})
    resp.headers["ETag"] = full_tag
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# Reading (課文) exercises: 'para' = one paragraph (target_id = set_id * 100 + index), modes
# 'order' (put its sentences in order) and 'gap' (write the missing 生字); 'story' = the whole
# lesson (target_id = set_id), mode 'order' (put the paragraphs in order).
# English sets: 'item' with 'trace' (copy the word while seeing it) and 'spell' (from the spoken
# word only); 'para'/'story' as above, where 'gap' means spelling the missing words.
# Japanese sets: 'item' with 'watch'/'trace'/'write' as for 生字, plus 'read' (pick the kana reading).
MODES = {"watch", "trace", "write", "order", "gap", "spell", "read"}
TARGETS = {"item", "word", "para", "story"}


def _parse_dt(v):
    if not isinstance(v, str):
        return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _int(v, lo: int, hi: int) -> int:
    return max(lo, min(hi, v)) if isinstance(v, int) and not isinstance(v, bool) else lo


@bp.post("/attempts/batch")
@student_required
def attempts_batch():
    """Upsert by client-generated UUID, so re-sending the same outbox is harmless."""
    s = current_student()
    raw = body().get("attempts")
    if not isinstance(raw, list) or len(raw) > 500:
        abort(400, "attempts must be a list (max 500).")
    parsed: dict[uuid.UUID, dict] = {}
    for a in raw:
        if not isinstance(a, dict):
            continue
        try:
            aid = uuid.UUID(str(a.get("id")))
        except ValueError:
            continue
        if a.get("mode") not in MODES or a.get("target_type") not in TARGETS:
            continue
        snap = a.get("settings_snapshot")
        parsed[aid] = dict(id=aid, student_id=s.id, target_type=a["target_type"],
                           target_id=_int(a.get("target_id"), 0, 2**31 - 1), mode=a["mode"],
                           mistakes=_int(a.get("mistakes"), 0, 10_000), stars=_int(a.get("stars"), 0, 3),
                           duration_ms=_int(a.get("duration_ms"), 0, 86_400_000),
                           settings_snapshot=snap if isinstance(snap, dict) else None,
                           client_created_at=_parse_dt(a.get("client_created_at")))
    existing = {row[0] for row in db.session.query(Attempt.id).filter(Attempt.id.in_(list(parsed))).all()} \
        if parsed else set()
    for aid, fields in parsed.items():
        if aid not in existing:
            db.session.add(Attempt(**fields))
    db.session.commit()
    # Everything parsed is now stored (new or already present): the client can clear these ids.
    return jsonify(accepted=[str(a) for a in parsed], best=best_stars(s.id))
