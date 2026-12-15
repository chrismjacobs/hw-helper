"""Quest state: load a student's current session, append events, build and broadcast snapshots."""
from __future__ import annotations

import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app

from ..extensions import db, socketio
from ..models import Student, utcnow
from . import replay
from .models import QuestEvent, QuestProfile, QuestSession, QuestTaskTemplate

# One gunicorn worker (Socket.IO without a message queue), so an in-process lock is enough to keep
# appends for a session in order, and presence can live in memory.
_lock = threading.Lock()
_display_seen: dict[int, int] = {}  # student_id -> last heartbeat (server ms)
DISPLAY_LIVE_MS = 40_000

SEED_TEMPLATES = [  # (name, icon, kind, levels, minutes per level)
    ("Chinese vocab", "pen", "vocab", 10, 2),  # the usual: 10 characters, one a level, 2 minutes each
    ("Math textbook", "math", "time", 2, 10),
    ("Math worksheet", "math", "time", 2, 12),
    ("Chinese reading", "book", "time", 3, 10),
    ("Chinese word list", "list", "time", 2, 10),
]


def now_ms() -> int:
    return int(time.time() * 1000)


def room(student_id: int) -> str:
    return f"quest:{student_id}"


def local_today():
    tz = current_app.config.get("APP_TZ") or "Asia/Taipei"
    return datetime.now(ZoneInfo(tz)).date()


def profile_for(student: Student) -> QuestProfile:
    p = db.session.get(QuestProfile, student.id)
    if p is None:
        p = QuestProfile(student_id=student.id)
        db.session.add(p)
        db.session.commit()
    return p


def templates_for(owner_id: int) -> list[QuestTaskTemplate]:
    rows = (QuestTaskTemplate.query.filter_by(owner_id=owner_id)
            .order_by(QuestTaskTemplate.sort, QuestTaskTemplate.id).all())
    if not rows:
        for i, (name, icon, kind, levels, mins) in enumerate(SEED_TEMPLATES):
            db.session.add(QuestTaskTemplate(owner_id=owner_id, name=name, icon=icon, kind=kind,
                                             default_levels=levels, default_minutes_per_level=mins, sort=i))
        db.session.commit()
        return templates_for(owner_id)
    return rows


def current_session(student_id: int) -> QuestSession | None:
    return (QuestSession.query.filter(QuestSession.student_id == student_id, QuestSession.status != "ended")
            .order_by(QuestSession.id.desc()).first())


def event_dicts(sess: QuestSession) -> list[dict]:
    return [{"id": e.id, "ts_ms": e.ts_ms, "type": e.type, "payload": e.payload or {}, "source": e.source}
            for e in sess.events]


def task_dicts(sess: QuestSession) -> list[dict]:
    return [{"id": t.id, "name": t.name, "icon": t.icon, "kind": t.kind, "levels": t.levels,
             "minutes_per_level": t.minutes_per_level, "level_chars": t.level_chars} for t in sess.tasks]


def replay_session(sess: QuestSession, settings: dict | None, at_ms: int) -> dict:
    return replay.replay(event_dicts(sess), task_dicts(sess), settings, at_ms, rings_start=sess.rings_start or 0)


# A session that is replaced without being ended (left running) stops costing rings this long after
# the parent's last action, so an abandoned session in full fog can't empty the collection overnight.
ABANDONED_AFTER_MS = 30 * 60 * 1000


def end_session(sess: QuestSession, prof: QuestProfile, source: str = "remote", abandoned: bool = False) -> None:
    """End a session and bank its ring balance into the profile (caller commits)."""
    t = now_ms()
    if abandoned and sess.events:
        t = min(t, max(e.ts_ms for e in sess.events) + ABANDONED_AFTER_MS)
    prof.rings = replay_session(sess, prof.settings, t)["rings"]
    append(sess, "session_ended", source=source)
    sess.status, sess.ended_at = "ended", utcnow()


def snapshot(student: Student) -> dict:
    prof = profile_for(student)
    sess = current_session(student.id)
    t = now_ms()
    if sess is None:
        core = replay.replay([], [], prof.settings, t, rings_start=prof.rings or 0)
        core["status"] = "idle"
    else:
        core = replay_session(sess, prof.settings, t)
    seen = _display_seen.get(student.id)
    core.update({
        "session": {"id": sess.id} if sess else None,
        "student": {"id": student.id, "nickname": student.nickname},
        "buddy": {"name": prof.buddy_name, "color": prof.buddy_color},
        "presence": {"display_last_seen_ms": seen, "display_online": bool(seen and t - seen < DISPLAY_LIVE_MS)},
    })
    return core


def broadcast(student: Student) -> dict:
    snap = snapshot(student)
    socketio.emit("snapshot", snap, to=room(student.id))
    return snap


def append(sess: QuestSession, type_: str, payload: dict | None = None, source: str = "remote") -> QuestEvent:
    ev = QuestEvent(session_id=sess.id, ts_ms=now_ms(), type=type_, payload=payload or {}, source=source)
    db.session.add(ev)
    db.session.flush()
    return ev


def apply_action(student: Student, type_: str, payload: dict) -> dict:
    """Validate a parent action against the replayed state, append it, broadcast. Returns the snapshot."""
    with _lock:
        sess = current_session(student.id)
        if sess is None:
            raise ValueError("No homework session is running.")
        prof = profile_for(student)
        state = replay_session(sess, prof.settings, now_ms())
        if type_ == "session_started":
            if state["status"] != "setup":
                raise ValueError("Homework has already started.")
            append(sess, "session_started")
            sess.status, sess.started_at = "active", utcnow()
        elif type_ == "mode_set":
            to = payload.get("to")
            if to not in ("on", "off"):
                raise ValueError("Mode must be on or off.")
            if state["mode"] not in ("on", "off"):
                raise ValueError("Homework isn't running.")
            if to != state["mode"]:
                append(sess, "mode_set", {"to": to})
        elif type_ in ("level_done", "task_skipped"):
            tid = state["current_task_id"]
            if tid is None or state["status"] != "active":
                raise ValueError("There is no current task.")
            if payload.get("session_task_id") not in (None, tid):
                return snapshot(student)  # stale double tap from an older snapshot: ignore
            task = next(t for t in state["tasks"] if t["id"] == tid)
            extra = {"level": task["levels_done"] + 1} if type_ == "level_done" else {}
            append(sess, type_, {"session_task_id": tid, **extra})
        elif type_ == "undo":
            target = replay.undo_target(event_dicts(sess))
            if target is None:
                raise ValueError("Nothing to undo.")
            append(sess, "undo", {"target_event_id": target})
        elif type_ == "session_ended":
            end_session(sess, prof)
        else:
            raise ValueError(f"Unknown action {type_!r}.")
        db.session.commit()
        db.session.expire(sess)  # reload events
    return broadcast(student)


def display_seen(student: Student) -> None:
    t = now_ms()
    _display_seen[student.id] = t
    socketio.emit("presence", {"display_last_seen_ms": t, "display_online": True}, to=room(student.id))
