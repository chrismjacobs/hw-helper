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
    if not (is_hanzi(char) or is_kana(char)):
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


def standard_stroke_data(char: str) -> dict | None:
    return _load_file(str(current_app.config["STROKE_DATA_DIR"]), char)


def stroke_data_many(chars) -> dict[str, dict | None]:
    chars = sorted({c for c in chars if is_hanzi(c)})
    overrides = {o.char: o.data for o in CharOverride.query.filter(CharOverride.char.in_(chars)).all() if o.data}
    d = str(current_app.config["STROKE_DATA_DIR"])
    return {c: overrides.get(c) or _load_file(d, c) for c in chars}


def stroke_data_ja(char: str) -> dict | None:
    """Japanese kanji/kana (AnimCJK). Never falls back to the Chinese data: same code point,
    different glyph or stroke order (王 田 馬). Includes "tw" (see scripts/build_strokes_ja.py)."""
    return _load_file(str(current_app.config["STROKE_DATA_DIR_JA"]), char)


def stroke_data_many_ja(chars) -> dict[str, dict | None]:
    return {c: stroke_data_ja(c) for c in sorted({c for c in chars if is_hanzi(c) or is_kana(c)})}


def is_kana(ch: str) -> bool:
    return len(ch) == 1 and "ぁ" <= ch <= "ヿ" and ch not in "゛゜・"


def is_hanzi(ch: str) -> bool:
    return len(ch) == 1 and ("㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿")
