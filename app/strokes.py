"""Stroke data: char_overrides first, then self-hosted hanzi-writer-data JSON files (CLAUDE.md §6)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from flask import current_app

from .extensions import db
from .models import CharOverride


@lru_cache(maxsize=4096)
def _load_file(directory: str, char: str) -> dict | None:
    if not is_hanzi(char):
        return None
    path = Path(directory) / f"{char}.json"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def stroke_data(char: str) -> dict | None:
    ov = db.session.get(CharOverride, char)
    if ov and ov.data:
        return ov.data
    return _load_file(str(current_app.config["STROKE_DATA_DIR"]), char)


def stroke_data_many(chars) -> dict[str, dict | None]:
    chars = sorted({c for c in chars if is_hanzi(c)})
    overrides = {o.char: o.data for o in CharOverride.query.filter(CharOverride.char.in_(chars)).all() if o.data}
    d = str(current_app.config["STROKE_DATA_DIR"])
    return {c: overrides.get(c) or _load_file(d, c) for c in chars}


def is_hanzi(ch: str) -> bool:
    return len(ch) == 1 and ("㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿")
