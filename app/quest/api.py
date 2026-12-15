"""Quest REST API (/api/quest/...). Parent actions come in here too; snapshots go out over Socket.IO."""
from __future__ import annotations

import re

from flask import Blueprint, abort, jsonify

from ..api.util import body, text
from ..extensions import db
from ..models import Student, VocabSet, new_token
from ..security import adult_required, current_adult
from . import service
from .models import QuestProfile, QuestSession, QuestSessionTask, QuestTaskTemplate

bp = Blueprint("quest", __name__)

BUDDY_COLORS = ["#4DA3FF", "#3CC6B0", "#9B8CFF", "#FF8A5B", "#F5C451", "#FF6FA8"]
MAX_TASKS = 8
MAX_CHARS = 60  # characters in one vocab task
MAX_LEVELS = 4  # time tasks
MAX_VOCAB_LEVELS = 20  # vocab tasks can go down to one character per level


def own_student(sid: int) -> Student:
    st = db.session.get(Student, sid)
    if st is None or st.group.owner_id != current_adult().id:
        abort(404)
    return st


def template_out(t: QuestTaskTemplate) -> dict:
    return {"id": t.id, "name": t.name, "icon": t.icon, "kind": t.kind, "default_levels": t.default_levels,
            "default_minutes_per_level": t.default_minutes_per_level}


def profile_out(p: QuestProfile) -> dict:
    return {"buddy": {"name": p.buddy_name, "color": p.buddy_color},
            "display_path": f"/quest/display/{p.display_token}", "settings": p.settings or {},
            "rings": p.rings or 0}


def split_levels(chars: list, levels: int) -> list[list]:
    """Balanced groups in order: 10 characters in 4 levels -> 3, 3, 2, 2."""
    levels = max(1, min(levels, len(chars)))
    base, extra = divmod(len(chars), levels)
    out, i = [], 0
    for n in range(levels):
        size = base + (1 if n < extra else 0)
        out.append(chars[i:i + size])
        i += size
    return out


def _int(v, lo: int, hi: int, what: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        abort(400, f"{what} must be a whole number from {lo} to {hi}.")
    return v


@bp.get("/quest/students")
@adult_required
def students():
    me = current_adult()
    out = []
    for g in me.groups:
        for st in g.students:
            sess = service.current_session(st.id)
            out.append({"id": st.id, "nickname": st.nickname, "avatar": st.avatar,
                        "session_status": sess.status if sess else None})
    return jsonify(students=out)


@bp.get("/quest/students/<int:sid>")
@adult_required
def student_detail(sid: int):
    st = own_student(sid)
    me = current_adult()
    sets = (VocabSet.query.filter_by(owner_id=me.id, lang="zh")
            .order_by(VocabSet.unit.is_(None), VocabSet.unit, VocabSet.id).all())
    return jsonify(profile=profile_out(service.profile_for(st)),
                   templates=[template_out(t) for t in service.templates_for(me.id) if not t.archived],
                   sets=[{"id": s.id, "title": s.title, "unit": s.unit, "chars": [i.char for i in s.items]}
                         for s in sets],
                   buddy_colors=BUDDY_COLORS,
                   snapshot=service.snapshot(st))


@bp.put("/quest/students/<int:sid>/buddy")
@adult_required
def set_buddy(sid: int):
    st = own_student(sid)
    data = body()
    p = service.profile_for(st)
    p.buddy_name = text(data, "name", 30, required=True)
    color = str(data.get("color", ""))
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        abort(400, "Colour must be a hex value like #4DA3FF.")
    p.buddy_color = color.upper()
    db.session.commit()
    service.broadcast(st)
    return jsonify(profile=profile_out(p))


@bp.put("/quest/students/<int:sid>/settings")
@adult_required
def set_settings(sid: int):
    """{fog_full_minutes}: minutes off task until full fog. It clears 3x faster (focusMode.MD §4.1).
    Applies at once, also to a running session (replay uses the current settings)."""
    st = own_student(sid)
    minutes = _int(body().get("fog_full_minutes"), 1, 30, "Minutes until full fog")
    p = service.profile_for(st)
    p.settings = {**(p.settings or {}), "fog_in_per_s": 1 / (minutes * 60), "fog_out_per_s": 3 / (minutes * 60)}
    db.session.commit()
    service.broadcast(st)
    return jsonify(profile=profile_out(p))


@bp.post("/quest/students/<int:sid>/display-link")
@adult_required
def reset_display_link(sid: int):
    """A new display link; the old one stops working (e.g. a lost phone)."""
    p = service.profile_for(own_student(sid))
    p.display_token = new_token()
    db.session.commit()
    return jsonify(profile=profile_out(p))


@bp.post("/quest/students/<int:sid>/sessions")
@adult_required
def create_session(sid: int):
    """Tonight's homework: {tasks: [{template_id, levels, minutes_per_level, count?, set_id?}]}.
    Vocab tasks need `count` (characters this session) and/or a 生字 set. Without a set the levels
    hold placeholders (null), which the display draws as dots; with one, the set's first `count`
    characters are shown. Any unfinished session for this student is ended first."""
    st = own_student(sid)
    me = current_adult()
    raw = body().get("tasks")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_TASKS:
        abort(400, f"Add between 1 and {MAX_TASKS} tasks.")
    templates = {t.id: t for t in service.templates_for(me.id)}
    tasks = []
    for pos, r in enumerate(raw):
        if not isinstance(r, dict) or r.get("template_id") not in templates:
            abort(400, "Pick a task from the list.")
        tpl = templates[r["template_id"]]
        max_levels = MAX_VOCAB_LEVELS if tpl.kind == "vocab" else MAX_LEVELS
        levels = _int(r.get("levels"), 1, max_levels, "Levels")
        minutes = _int(r.get("minutes_per_level"), 1, 60, "Minutes per level")
        task = QuestSessionTask(template_id=tpl.id, name=tpl.name, icon=tpl.icon, kind=tpl.kind,
                                position=pos, levels=levels, minutes_per_level=minutes)
        if tpl.kind == "vocab":
            chars: list = []
            if r.get("set_id"):
                vs = db.session.get(VocabSet, r["set_id"])
                if vs is None or vs.owner_id != me.id or vs.lang != "zh" or not vs.items:
                    abort(400, f"That 生字 set can't be used for {tpl.name}.")
                task.set_id = vs.id
                chars = [i.char for i in vs.items]
            if r.get("count") is None and not chars:
                abort(400, f"Say how many characters for {tpl.name}.")
            count = _int(r.get("count", len(chars)), 1, MAX_CHARS, "Characters this session")
            chars = (chars + [None] * count)[:count]
            task.level_chars = split_levels(chars, levels)
            task.levels = len(task.level_chars)
        tasks.append(task)

    with service._lock:
        old = service.current_session(st.id)
        prof = service.profile_for(st)
        if old is not None:  # left running: bank its rings, as if ended soon after the last action
            service.end_session(old, prof, source="system", abandoned=True)
        sess = QuestSession(student_id=st.id, local_date=service.local_today(), tasks=tasks,
                            rings_start=prof.rings or 0)
        db.session.add(sess)
        db.session.flush()
        service.append(sess, "session_created", {"task_ids": [t.id for t in tasks]})
        db.session.commit()
    return jsonify(snapshot=service.broadcast(st)), 201


@bp.post("/quest/students/<int:sid>/actions")
@adult_required
def action(sid: int):
    st = own_student(sid)
    data = body()
    payload = data.get("payload") or {}
    if not isinstance(payload, dict):
        abort(400, "payload must be an object.")
    try:
        snap = service.apply_action(st, str(data.get("type", "")), payload)
    except ValueError as e:
        abort(409, str(e))
    return jsonify(snapshot=snap)


# --- display (no login: the long random token in the link is the credential) ---------------------

def display_student(token: str) -> Student:
    p = QuestProfile.query.filter_by(display_token=token).first()
    if p is None:
        abort(404, "This display link is not valid any more.")
    return db.session.get(Student, p.student_id)


@bp.get("/quest/display/<token>")
def display_snapshot(token: str):
    return jsonify(snapshot=service.snapshot(display_student(token)))


@bp.post("/quest/display/<token>/heartbeat")
def display_heartbeat(token: str):
    """Every 15 s from the display: shows 'Display live' on the remote, and as an ordinary HTTP
    request it also keeps a free Render instance awake during homework."""
    service.display_seen(display_student(token))
    return jsonify(ok=True, server_now_ms=service.now_ms())

