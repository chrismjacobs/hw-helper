"""Groups, students and per-student settings (adults), plus on-device settings changes behind the parent PIN."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from ..extensions import db
from ..models import Group, Student, StudentSettings, new_join_code, new_token
from ..security import adult_required, check_device_pin, current_adult, current_student, student_required
from ..settings_defaults import merge_settings
from .auth import pin_string
from .util import body, get_or_404, text

bp = Blueprint("groups", __name__)

AVATARS = ["🐼", "🐯", "🐰", "🦊", "🐨", "🐸", "🐵", "🐧", "🦁", "🐶", "🐱", "🐻", "🐳", "🦄", "🐢", "🐙"]


def own_group(gid: int) -> Group:
    g = get_or_404(Group, gid)
    if g.owner_id != current_adult().id:
        abort(404)
    return g


def own_student(sid: int) -> Student:
    s = get_or_404(Student, sid)
    if s.group.owner_id != current_adult().id:
        abort(404)
    return s


def student_out(s: Student, with_token: bool = False) -> dict:
    d = {"id": s.id, "group_id": s.group_id, "nickname": s.nickname, "avatar": s.avatar,
         "has_pin": bool(s.pin_hash)}
    if with_token:
        d["login_path"] = f"/api/auth/student/{s.login_token}"
    return d


def group_out(g: Group) -> dict:
    return {"id": g.id, "name": g.name, "join_code": g.join_code,
            "students": [student_out(s, with_token=True) for s in g.students]}


def settings_of(s: Student) -> dict:
    return merge_settings(s.settings_row.settings if s.settings_row else None)


def save_settings(s: Student, update: dict) -> dict:
    merged = merge_settings(settings_of(s), update)
    if s.settings_row:
        s.settings_row.settings = merged
    else:
        s.settings_row = StudentSettings(student_id=s.id, settings=merged)
    db.session.commit()
    return merged


@bp.get("/avatars")
def avatars():
    return jsonify(avatars=AVATARS)


@bp.get("/groups")
@adult_required
def list_groups():
    gs = Group.query.filter_by(owner_id=current_adult().id).order_by(Group.id).all()
    return jsonify(groups=[group_out(g) for g in gs])


@bp.post("/groups")
@adult_required
def create_group():
    name = text(body(), "name", 120, required=True)
    for _ in range(5):  # retry on the rare join-code collision
        g = Group(owner_id=current_adult().id, name=name, join_code=new_join_code())
        db.session.add(g)
        try:
            db.session.commit()
            return jsonify(group=group_out(g)), 201
        except IntegrityError:
            db.session.rollback()
    abort(500, "Could not create a join code.")


@bp.patch("/groups/<int:gid>")
@adult_required
def update_group(gid):
    g = own_group(gid)
    data = body()
    if "name" in data:
        g.name = text(data, "name", 120, required=True)
    if data.get("new_join_code"):
        g.join_code = new_join_code()
    db.session.commit()
    return jsonify(group=group_out(g))


@bp.delete("/groups/<int:gid>")
@adult_required
def delete_group(gid):
    db.session.delete(own_group(gid))
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/groups/<int:gid>/students")
@adult_required
def create_student(gid):
    g = own_group(gid)
    data = body()
    avatar = data.get("avatar") if data.get("avatar") in AVATARS else AVATARS[len(g.students) % len(AVATARS)]
    s = Student(group_id=g.id, nickname=text(data, "nickname", 60, required=True), avatar=avatar)
    db.session.add(s)
    db.session.commit()
    return jsonify(student=student_out(s, with_token=True)), 201


@bp.patch("/students/<int:sid>")
@adult_required
def update_student(sid):
    s = own_student(sid)
    data = body()
    if "nickname" in data:
        s.nickname = text(data, "nickname", 60, required=True)
    if data.get("avatar") in AVATARS:
        s.avatar = data["avatar"]
    if "pin" in data:
        s.pin_hash = None if data["pin"] is None else generate_password_hash(pin_string(data["pin"]))
    if data.get("new_login_token"):
        s.login_token = new_token()  # invalidates the old QR code
    db.session.commit()
    return jsonify(student=student_out(s, with_token=True))


@bp.delete("/students/<int:sid>")
@adult_required
def delete_student(sid):
    db.session.delete(own_student(sid))
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/students/<int:sid>/settings")
@adult_required
def get_settings(sid):
    return jsonify(settings=settings_of(own_student(sid)))


@bp.put("/students/<int:sid>/settings")
@adult_required
def put_settings(sid):
    return jsonify(settings=save_settings(own_student(sid), body()))


@bp.put("/student/settings")
@student_required
def put_settings_on_device():
    """Settings changed on the child's iPad. The parent PIN (owner of the child's group) is
    re-checked here; the device also checks it offline against the cached hash."""
    data = body()
    s = current_student()
    if not check_device_pin(s.group.owner.parent_pin_hash, str(data.get("parent_pin", ""))):
        abort(403, "Parent PIN is not right.")
    return jsonify(settings=save_settings(s, data.get("settings") or {}))


@bp.get("/students/<int:sid>/qr")
@adult_required
def student_link(sid):
    s = own_student(sid)
    return jsonify(url=request.host_url.rstrip("/") + f"/api/auth/student/{s.login_token}")
