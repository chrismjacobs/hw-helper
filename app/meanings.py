"""English meaning suggestions for characters and words (CLAUDE.md §8).

1. CC-CEDICT (free, offline, CC BY-SA 4.0): app/data/cedict.tsv.gz, built by scripts/build_cedict.py.
   For polyphones the entry whose reading matches the zhuyin wins (著 ㄓㄠˊ vs ㄓㄨˋ).
2. OpenAI, only when the dictionary has no entry and OPENAI_API_KEY is set.

Always just a suggestion: the set editor fills an empty Meaning box and the adult can change it.
"""
from __future__ import annotations

import gzip
import json
import os
import threading
from functools import lru_cache
from pathlib import Path

from flask import current_app

CEDICT_PATH = Path(__file__).resolve().parent / "data" / "cedict.tsv.gz"
_dict: dict[str, list[tuple[str, str]]] | None = None
_lock = threading.Lock()


class MeaningUnavailable(Exception):
    """The AI fallback failed (bad key, rate limit, network...). The message is safe to show."""


def _load() -> dict[str, list[tuple[str, str]]]:
    global _dict
    with _lock:
        if _dict is None:
            d: dict[str, list[tuple[str, str]]] = {}
            if CEDICT_PATH.exists():
                with gzip.open(CEDICT_PATH, "rt", encoding="utf-8") as f:
                    for line in f:
                        trad, zy, gloss = line.rstrip("\n").split("\t")
                        d.setdefault(trad, []).append((zy, gloss))
            _dict = d
    return _dict


def lookup(text: str, zhuyin: str = "") -> str:
    entries = _load().get(text) or []
    for zy, gloss in entries:
        if zhuyin and zy == zhuyin:
            return gloss
    return entries[0][1] if entries else ""


PROMPT_CHAR = ("Give a short English meaning (1-5 words) of the Traditional Chinese character 「{text}」{reading} "
               "for a Taiwanese primary-school child learning to write it. Use its most common everyday sense.")
PROMPT_WORD = ("Give a short English meaning (1-5 words) of the Traditional Chinese word 「{text}」{reading} "
               "for a Taiwanese primary-school child. It is a practice word for the character 「{char}」.")
SYSTEM = 'Reply with JSON only: {"meaning": "..."}. No pinyin, no zhuyin, no explanation.'


@lru_cache(maxsize=2048)
def _ai(text: str, char: str, zhuyin: str) -> str:
    import openai

    reading = f" (read {zhuyin})" if zhuyin else ""
    prompt = (PROMPT_WORD.format(text=text, char=char, reading=reading) if char and len(text) > 1
              else PROMPT_CHAR.format(text=text, reading=reading))
    try:
        client = openai.OpenAI(timeout=20)
        r = client.chat.completions.create(
            model=current_app.config["OPENAI_MODEL"],
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            max_completion_tokens=2000,
        )
    except openai.AuthenticationError as e:
        raise MeaningUnavailable("OPENAI_API_KEY is invalid.") from e
    except openai.RateLimitError as e:
        raise MeaningUnavailable("OpenAI rate limit or quota reached.") from e
    except openai.APIStatusError as e:
        raise MeaningUnavailable(f"OpenAI API error {e.status_code}.") from e
    except openai.APIConnectionError as e:
        raise MeaningUnavailable("Could not reach the OpenAI API.") from e
    content = r.choices[0].message.content or "{}"
    try:
        return str(json.loads(content).get("meaning", "")).strip()[:200]
    except (ValueError, AttributeError):
        return ""


def suggest_meaning(text: str, char: str = "", zhuyin: str = "") -> dict:
    """{meaning, source}: source is 'cedict', 'ai' or None (nothing found / no key)."""
    gloss = lookup(text, zhuyin)
    if gloss:
        return {"meaning": gloss, "source": "cedict"}
    if not os.environ.get("OPENAI_API_KEY"):
        return {"meaning": "", "source": None}
    gloss = _ai(text, char, zhuyin)
    return {"meaning": gloss, "source": "ai" if gloss else None}
