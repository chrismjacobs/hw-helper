"""Auth helpers: current user lookups, decorators, PIN hashing."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from functools import wraps

from flask import abort, g, session

from .extensions import db
from .models import Adult, Student

PIN_ITERATIONS = 100_000


def hash_device_pin(pin: str) -> str:
    """PBKDF2-SHA256 in a format the browser can verify offline with WebCrypto.

    Format: pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>. A 4-digit PIN is a child lock,
    not strong security; hashing just keeps the raw PIN out of storage.
    """
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return f"pbkdf2_sha256${PIN_ITERATIONS}${salt.hex()}${dk.hex()}"


def check_device_pin(stored: str | None, pin: str) -> bool:
    if not stored:
        return False
    try:
        _, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except ValueError:
        return False


def current_adult() -> Adult | None:
    if "adult" not in g:
        aid = session.get("adult_id")
        g.adult = db.session.get(Adult, aid) if aid else None
    return g.adult


def current_student() -> Student | None:
    if "student" not in g:
        sid = session.get("student_id")
        g.student = db.session.get(Student, sid) if sid else None
    return g.student


def adult_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_adult():
            abort(401)
        return fn(*args, **kwargs)
    return wrapper


def student_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_student():
            abort(401)
        return fn(*args, **kwargs)
    return wrapper
