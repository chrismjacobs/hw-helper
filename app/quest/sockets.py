"""Socket.IO: clients join their student's room and receive `snapshot` (and `presence`) pushes.

Connect with auth {display_token} (the display) or {student_id} plus the adult's session cookie
(the remote). The server sends the current snapshot straight away, so a reconnect is a full resync.
Parent actions go through POST /api/quest/students/<id>/actions.
"""
from __future__ import annotations

from flask_socketio import emit, join_room

from ..extensions import db, socketio
from ..models import Student
from ..security import current_adult
from . import service
from .models import QuestProfile


def _student_for(auth) -> tuple[Student | None, str]:
    auth = auth if isinstance(auth, dict) else {}
    token = auth.get("display_token")
    if isinstance(token, str) and token:
        p = QuestProfile.query.filter_by(display_token=token).first()
        return (db.session.get(Student, p.student_id) if p else None), "display"
    adult = current_adult()
    sid = auth.get("student_id")
    if adult and isinstance(sid, int):
        st = db.session.get(Student, sid)
        if st and st.group.owner_id == adult.id:
            return st, "remote"
    return None, ""


def on_connect(auth=None):
    student, role = _student_for(auth)
    if student is None:
        return False  # refuse the connection
    join_room(service.room(student.id))
    if role == "display":
        service.display_seen(student)
    emit("snapshot", service.snapshot(student))


def register() -> None:
    """Attach the handlers to the current Socket.IO server. Called from create_app after
    socketio.init_app: a decorator at import time would only reach the first app's server."""
    socketio.on_event("connect", on_connect)
