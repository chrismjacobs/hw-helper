"""Parent progress view: stars per character and word, weakest first."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, request
from sqlalchemy import func

from ..extensions import db
from ..models import Attempt, Deck, DeckAssignment
from ..security import adult_required
from .groups import own_student

bp = Blueprint("progress", __name__)


@bp.get("/progress")
@adult_required
def progress():
    sid = request.args.get("student_id", type=int)
    if not sid:
        abort(400, "student_id is required.")
    s = own_student(sid)

    stats: dict[tuple[str, int], dict] = {}
    rows = (db.session.query(Attempt.target_type, Attempt.target_id, Attempt.mode,
                             func.max(Attempt.stars), func.count(), func.sum(Attempt.mistakes),
                             func.max(Attempt.client_created_at))
            .filter(Attempt.student_id == s.id)
            .group_by(Attempt.target_type, Attempt.target_id, Attempt.mode).all())
    for ttype, tid, mode, best, n, mistakes, last in rows:
        st = stats.setdefault((ttype, tid), {"best": {}, "attempts": 0, "write_attempts": 0,
                                             "write_mistakes": 0, "last": None})
        st["best"][mode] = best or 0
        st["attempts"] += n
        if mode in ("write", "spell"):  # from memory: 寫 for 生字, spell for English words
            st["write_attempts"] += n
            st["write_mistakes"] += mistakes or 0
        last = last.isoformat() if hasattr(last, "isoformat") else (str(last) if last else None)
        if last and (st["last"] is None or last > st["last"]):
            st["last"] = last

    decks = (Deck.query.join(DeckAssignment, DeckAssignment.deck_id == Deck.id)
             .filter(DeckAssignment.group_id == s.group_id).order_by(Deck.id).all())
    seen, entries = set(), []

    def entry(kind, obj, label, zhuyin, set_title):
        st = stats.get((kind, obj.id), {})
        best = st.get("best", {})
        wa = st.get("write_attempts", 0)
        return {"type": kind, "id": obj.id, "label": label, "zhuyin": zhuyin, "set": set_title,
                "best_write": max(best.get("write", 0), best.get("spell", 0)), "best_trace": best.get("trace", 0),
                "attempts": st.get("attempts", 0),
                "avg_write_mistakes": round(st.get("write_mistakes", 0) / wa, 1) if wa else None,
                "last": st.get("last")}

    readings = []

    def reading_entry(vs):
        """課文 exercises: best stars per paragraph for 排句子 (order) and 填空 (gap), plus 排段落."""
        paras = []
        for n, p in enumerate(vs.reading["paragraphs"]):
            best = stats.get(("para", vs.id * 100 + n), {}).get("best", {})
            paras.append({"n": n, "start": p["text"][:28 if vs.lang == "en" else 12], "order": best.get("order"), "gap": best.get("gap")})
        st = stats.get(("story", vs.id), {})
        return {"set_id": vs.id, "set": vs.title, "title": vs.reading.get("title") or vs.title,
                "sections": st.get("best", {}).get("order"), "paragraphs": paras}

    for d in decks:
        for ds in d.deck_sets:
            if ds.set_id in seen:
                continue
            seen.add(ds.set_id)
            if ds.set.lang != "ja" and ds.set.reading and ds.set.reading.get("paragraphs"):  # no ja story exercises yet
                readings.append(reading_entry(ds.set))
            for item in ds.set.items:
                if ds.set.lang == "en":  # English word: show its Chinese gloss where zhuyin would go
                    entries.append(entry("item", item, item.char, item.meaning, ds.set.title))
                    continue
                entries.append(entry("item", item, item.char, item.zhuyin, ds.set.title))
                for w in item.words:
                    entries.append(entry("word", w, w.word, " ".join(w.zhuyin or []), ds.set.title))

    # Weak first: fewest stars from memory, then most slips, then least practised.
    entries.sort(key=lambda e: (e["best_write"], -(e["avg_write_mistakes"] or 0), e["attempts"]))
    total = len(entries)
    return jsonify(student={"id": s.id, "nickname": s.nickname, "avatar": s.avatar},
                   summary={"targets": total,
                            "mastered": sum(1 for e in entries if e["best_write"] == 3),
                            "not_started": sum(1 for e in entries if e["attempts"] == 0),
                            "stars": sum(e["best_write"] for e in entries), "max_stars": total * 3},
                   entries=entries, readings=readings)
