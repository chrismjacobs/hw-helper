from __future__ import annotations

from flask import abort, request


def body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Expected a JSON object.")
    return data


def text(data: dict, key: str, max_len: int, required: bool = False, default: str = "") -> str:
    v = data.get(key, default)
    if v is None:
        v = ""
    if not isinstance(v, str):
        abort(400, f"'{key}' must be text.")
    v = v.strip()
    if required and not v:
        abort(400, f"'{key}' is required.")
    if len(v) > max_len:
        abort(400, f"'{key}' is too long (max {max_len}).")
    return v


def get_or_404(model, ident):
    from ..extensions import db

    obj = db.session.get(model, ident)
    if obj is None:
        abort(404)
    return obj
