"""Adult login (email + password) and student sign-in (QR token, or join code + avatar + picture PIN)."""
from __future__ import annotations

import hmac

from flask import Blueprint, abort, current_app, jsonify, redirect, session
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import Adult, Group, Student
from ..security import check_device_pin, current_adult, current_student, hash_device_pin, is_master
from .util import body, text

bp = Blueprint("auth", __name__)

PIN_PICTURES = 9  # the picture keypad shows 9 pictures; a PIN is 4 taps


def adult_json(a: Adult) -> dict:
    return {"id": a.id, "email": a.email, "role": a.role, "has_parent_pin": bool(a.parent_pin_hash),
            "is_master": is_master(a)}


def student_json(s: Student) -> dict:
    return {"id": s.id, "nickname": s.nickname, "avatar": s.avatar, "group_id": s.group_id,
            "group_name": s.group.name}


def pin_string(pin) -> str:
    """A picture PIN arrives as a list of 4 picture indices, e.g. [3, 0, 8, 2]."""
    if (not isinstance(pin, list) or len(pin) != 4
            or not all(isinstance(p, int) and not isinstance(p, bool) and 0 <= p < PIN_PICTURES for p in pin)):
        abort(400, "PIN must be 4 pictures.")
    return "-".join(str(p) for p in pin)


@bp.post("/auth/login")
def login():
    data = body()
    email = text(data, "email", 255, required=True).lower()
    password = data.get("password") or ""
    adult = Adult.query.filter_by(email=email).first()
    if not adult or not check_password_hash(adult.password_hash, password):
        abort(401, "Email or password is incorrect.")
    session.clear()
    session.permanent = True
    session["adult_id"] = adult.id
    return jsonify(adult=adult_json(adult))


@bp.post("/auth/register")
def register():
    """Invite-only: enabled only when INVITE_CODE is set in the environment."""
    code = current_app.config.get("INVITE_CODE")
    data = body()
    if not code or not hmac.compare_digest(str(data.get("invite_code", "")), code):
        abort(403, "Registration needs a valid invite code.")
    email = text(data, "email", 255, required=True).lower()
    password = data.get("password") or ""
    if "@" not in email or len(password) < 8:
        abort(400, "Use a valid email and a password of at least 8 characters.")
    if Adult.query.filter_by(email=email).first():
        abort(409, "That email is already registered.")
    role = data.get("role") if data.get("role") in ("parent", "teacher") else "parent"
    adult = Adult(email=email, password_hash=generate_password_hash(password), role=role)
    db.session.add(adult)
    db.session.commit()
    session.clear()
    session.permanent = True
    session["adult_id"] = adult.id
    return jsonify(adult=adult_json(adult)), 201


@bp.post("/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
def me():
    a, s = current_adult(), current_student()
    return jsonify(adult=adult_json(a) if a else None, student=student_json(s) if s else None)


@bp.put("/auth/parent-pin")
def set_parent_pin():
    adult = current_adult()
    if not adult:
        abort(401)
    pin = str(body().get("pin", ""))
    if len(pin) != 4 or not pin.isdigit():
        abort(400, "Parent PIN must be 4 digits.")
    adult.parent_pin_hash = hash_device_pin(pin)
    db.session.commit()
    return jsonify(adult=adult_json(adult))


# --- students -----------------------------------------------------------------------------------

def _student_session(student: Student) -> None:
    # A child's iPad stays signed in for a year. An adult session on the same browser is kept,
    # so a parent can set things up and then hand the iPad over.
    adult_id = session.get("adult_id")
    session.clear()
    session.permanent = True
    session["student_id"] = student.id
    if adult_id:
        session["adult_id"] = adult_id


@bp.get("/auth/student/<token>")
def student_token_login(token: str):
    student = Student.query.filter_by(login_token=token).first()
    if not student:
        return redirect("/join?bad=1")
    _student_session(student)
    return redirect("/")


@bp.get("/auth/join/<code>")
def join_lookup(code: str):
    group = Group.query.filter_by(join_code=code.strip().upper()).first()
    if not group:
        abort(404, "No class with that code.")
    return jsonify(group={"id": group.id, "name": group.name},
                   students=[{"id": s.id, "nickname": s.nickname, "avatar": s.avatar,
                              "has_pin": bool(s.pin_hash)} for s in group.students])


@bp.post("/auth/student/pin")
def student_pin_login():
    data = body()
    group = Group.query.filter_by(join_code=str(data.get("join_code", "")).strip().upper()).first()
    if not group:
        abort(404, "No class with that code.")
    student = Student.query.filter_by(id=data.get("student_id"), group_id=group.id).first()
    if not student:
        abort(404)
    if student.pin_hash:
        if not check_password_hash(student.pin_hash, pin_string(data.get("pin"))):
            abort(401, "That PIN is not right. Try again!")
    _student_session(student)
    return jsonify(student=student_json(student))


# --- parent mode / child mode on one adult login ---------------------------------------------------

@bp.post("/auth/child-mode")
def child_mode():
    """A signed-in adult hands the iPad to one of their children. The adult login is kept, so
    parent mode is one parent PIN away (POST /auth/parent-mode)."""
    adult = current_adult()
    if not adult:
        abort(401)
    student = db.session.get(Student, body().get("student_id"))
    if not student or student.group.owner_id != adult.id:
        abort(404)
    if not adult.parent_pin_hash:
        abort(400, "Set a parent PIN first, so you can switch back to parent mode.")
    _student_session(student)
    return jsonify(student=student_json(student))


@bp.post("/auth/parent-mode")
def parent_mode():
    """Back from child mode: the parent PIN unlocks the adult login kept in the session."""
    adult = current_adult()
    if not adult:
        abort(401)
    if adult.parent_pin_hash and not check_device_pin(adult.parent_pin_hash, str(body().get("pin", ""))):
        abort(403, "Wrong PIN.")
    session.pop("student_id", None)
    return jsonify(adult=adult_json(adult))


@bp.post("/auth/student/logout")
def student_logout():
    session.pop("student_id", None)
    return jsonify(ok=True)
