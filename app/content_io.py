"""Serialising sets and applying nested edits.

One code path is used by the set editor, the seed loader and the scan review screen. Edits are
diff-applied (rows with an `id` are updated, rows without are created, missing rows are deleted)
so item/word ids stay stable and practice history keeps pointing at the right target.
"""
from __future__ import annotations

import re

from flask import abort

from .extensions import db
from .models import ItemWord, SetItem, VocabSet
from .strokes import is_hanzi
from .zhuyin import suggest


def word_out(w: ItemWord) -> dict:
    return {"id": w.id, "word": w.word, "zhuyin": list(w.zhuyin or []), "meaning": w.meaning, "sort": w.sort}


def item_out(i: SetItem) -> dict:
    return {"id": i.id, "char": i.char, "zhuyin": i.zhuyin, "meaning": i.meaning, "sort": i.sort,
            "words": [word_out(w) for w in i.words]}


def set_out(s: VocabSet, full: bool = True) -> dict:
    d = {"id": s.id, "title": s.title, "unit": s.unit, "shared": s.shared, "owner_id": s.owner_id,
         "lang": s.lang or "zh",
         "updated_at": s.updated_at.isoformat() if s.updated_at else None, "item_count": len(s.items),
         "has_reading": bool(s.reading and s.reading.get("paragraphs"))}
    if full:
        d["items"] = [item_out(i) for i in s.items]
        d["reading"] = s.reading or None
        d["audio"] = s.audio or {}
    else:
        d["chars"] = {"en": ", ", "ja": "、"}.get(s.lang, "").join(i.char for i in s.items)
        if (s.lang or "zh") == "zh":
            # The other characters in the 詞語 (written in word mode too), in order, once each.
            main = {i.char for i in s.items}
            seen: dict[str, None] = {}
            for i in s.items:
                for w in i.words:
                    for c in w.word:
                        if is_hanzi(c) and c not in main:
                            seen.setdefault(c)
            d["word_chars"] = "".join(seen)
    return d


def _str(v, max_len: int, what: str) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        abort(400, f"{what} must be text.")
    v = v.strip()
    if len(v) > max_len:
        abort(400, f"{what} is too long.")
    return v


def _clean_word(raw: dict) -> dict:
    word = _str(raw.get("word"), 8, "Word")
    chars = list(word)
    if not 1 <= len(chars) <= 8 or not all(is_hanzi(c) for c in chars):
        abort(400, f"Word '{word}' must be 1–8 Chinese characters.")
    zy = raw.get("zhuyin")
    if isinstance(zy, str):
        zy = zy.split()
    if not isinstance(zy, list) or len(zy) != len(chars) or not all(isinstance(z, str) and z.strip() for z in zy):
        zy = [x["zhuyin"] for x in suggest(word)]  # fill gaps; the adult confirms in the editor
    return {"word": word, "zhuyin": [_str(z, 16, "Zhuyin") for z in zy],
            "meaning": _str(raw.get("meaning"), 200, "Meaning")}


LANGS = ("zh", "en", "ja")
# An English spelling word: letters, optionally joined by an apostrophe or hyphen (don't, follow-me).
EN_WORD = re.compile(r"^[A-Za-z]+(?:['’-][A-Za-z]+)*$")


def _clean_en_item(raw: dict) -> dict:
    word = _str(raw.get("char"), 32, "Word").replace("’", "'")
    if not EN_WORD.match(word):
        abort(400, f"'{word}' must be one English word (letters only).")
    return {"char": word, "zhuyin": "", "meaning": _str(raw.get("meaning"), 200, "Meaning"), "words": []}


# Japanese: kanji (incl. 々) and kana. Readings (furigana) are kana only.
KANA = r"ぁ-ゖゝゞァ-ヺー-ヿ"
KANJI = r"一-鿿㐀-䶿豈-﫿々〆ヶ"
JA_WORD = re.compile(f"^[{KANJI}{KANA}]{{1,12}}$")
KANA_ONLY = re.compile(f"^[{KANA}]+$")
HAS_KANJI = re.compile(f"[{KANJI}]")
# Furigana in a Japanese story: 漢字{よみ} applies to the run of kanji just before the braces.
RUBY = re.compile(f"([{KANJI}]+)\\{{([^{{}}]*)\\}}")


def _clean_ja_item(raw: dict) -> dict:
    """One thing to write: a kanji (王), a kanji word (馬車) or a kana word (はだし).
    `zhuyin` holds the kana reading (needed when there is a kanji); `meaning` a Chinese/English gloss."""
    word = _str(raw.get("char"), 12, "Word")
    if not JA_WORD.match(word):
        abort(400, f"'{word}' must be 1–12 Japanese characters (kanji or kana).")
    reading = _str(raw.get("zhuyin"), 32, "Reading").replace(" ", "")
    if reading and not KANA_ONLY.match(reading):
        abort(400, f"The reading of '{word}' must be kana (e.g. おう).")
    if HAS_KANJI.search(word) and not reading:
        abort(400, f"'{word}' has kanji: add its reading in kana.")
    return {"char": word, "zhuyin": reading, "meaning": _str(raw.get("meaning"), 200, "Meaning"), "words": []}


def ja_plain(text: str, kana: bool = False) -> str:
    """Story text without furigana markup: the kanji (default) or the readings (for read-aloud)."""
    return RUBY.sub(lambda m: m.group(2) if kana else m.group(1), text)


def _clean_ja_text(v, what: str) -> str:
    t = " ".join(_str(v, MAX_PARAGRAPH_CHARS, what).replace("　", " ").split())
    for m in RUBY.finditer(t):
        if not KANA_ONLY.match(m.group(2)):
            abort(400, f"{what}: the reading in {m.group(0)} must be kana.")
    if "{" in RUBY.sub("", t) or "}" in RUBY.sub("", t):
        abort(400, f"{what}: write furigana straight after the kanji, like 王{{おう}}さま.")
    return t


def _clean_ja_reading(raw) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        abort(400, "Reading must be an object.")
    paras = raw.get("paragraphs") or []
    if not isinstance(paras, list) or len(paras) > MAX_PARAGRAPHS:
        abort(400, f"Reading: up to {MAX_PARAGRAPHS} paragraphs.")
    out = [{"text": t} for p in paras if isinstance(p, dict) and (t := _clean_ja_text(p.get("text"), "Paragraph"))]
    if not out:
        return None
    return {"title": _clean_ja_text(raw.get("title"), "Reading title"),
            "author": _str(raw.get("author"), 60, "Author"), "paragraphs": out}


def _clean_item(raw: dict, lang: str = "zh") -> dict:
    if lang == "en":
        return _clean_en_item(raw)
    if lang == "ja":
        return _clean_ja_item(raw)
    char = _str(raw.get("char"), 1, "Character")
    if not is_hanzi(char):
        abort(400, "Each main character must be one Chinese character.")
    zy = _str(raw.get("zhuyin"), 32, "Zhuyin") or suggest(char)[0]["zhuyin"]
    words = raw.get("words") or []
    if not isinstance(words, list) or len(words) > 6:
        abort(400, "Up to 6 words per character.")
    return {"char": char, "zhuyin": zy, "meaning": _str(raw.get("meaning"), 200, "Meaning"),
            "words": [{**_clean_word(w), "id": w.get("id")} for w in words if isinstance(w, dict)]}


MAX_PARAGRAPHS = 40
MAX_PARAGRAPH_CHARS = 600


def clean_reading(raw, lang: str = "zh") -> dict | None:
    """{title, author, paragraphs: [{text, zhuyin: [...]}]} → cleaned, or None for no reading.

    `zhuyin` holds one string per character of `text` ("" for punctuation). If it is missing or no
    longer lines up with the text, it is re-suggested; the adult corrects it in the editor.
    English readings keep single spaces between words and have no zhuyin."""
    if lang == "en":
        return _clean_en_reading(raw)
    if lang == "ja":
        return _clean_ja_reading(raw)
    if raw is None:
        return None
    if not isinstance(raw, dict):
        abort(400, "Reading must be an object.")
    paras = raw.get("paragraphs") or []
    if not isinstance(paras, list) or len(paras) > MAX_PARAGRAPHS:
        abort(400, f"Reading: up to {MAX_PARAGRAPHS} paragraphs.")
    out = []
    for p in paras:
        if not isinstance(p, dict):
            continue
        t = "".join(_str(p.get("text"), MAX_PARAGRAPH_CHARS, "Paragraph").split())  # no spaces/newlines
        if not t:
            continue
        chars = list(t)
        zy = p.get("zhuyin")
        if not (isinstance(zy, list) and len(zy) == len(chars) and all(isinstance(z, str) for z in zy)):
            zy = [x["zhuyin"] for x in suggest(t)]
        zy = [z.strip()[:16] if is_hanzi(c) else "" for c, z in zip(chars, zy)]
        out.append({"text": t, "zhuyin": zy})
    if not out:
        return None
    return {"title": _str(raw.get("title"), 60, "Reading title"),
            "author": _str(raw.get("author"), 60, "Author"), "paragraphs": out}


MAX_EN_PARAGRAPH_CHARS = 2000


def _clean_en_reading(raw) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        abort(400, "Reading must be an object.")
    paras = raw.get("paragraphs") or []
    if not isinstance(paras, list) or len(paras) > MAX_PARAGRAPHS:
        abort(400, f"Reading: up to {MAX_PARAGRAPHS} paragraphs.")
    out = []
    for p in paras:
        if not isinstance(p, dict):
            continue
        t = " ".join(_str(p.get("text"), MAX_EN_PARAGRAPH_CHARS, "Paragraph").split())
        if t:
            out.append({"text": t})
    if not out:
        return None
    return {"title": _str(raw.get("title"), 60, "Reading title"),
            "author": _str(raw.get("author"), 60, "Author"), "paragraphs": out}


def apply_set(vs: VocabSet, data: dict) -> VocabSet:
    """Apply {title, unit, shared, reading?, items:[{id?, char, zhuyin, meaning, words:[{id?, ...}]}]}.
    `lang` is set by create_set only: changing it later would turn every item invalid."""
    lang = vs.lang or "zh"
    if "reading" in data:
        vs.reading = clean_reading(data.get("reading"), lang)
    if "title" in data:
        vs.title = _str(data.get("title"), 200, "Title") or "未命名"
    if "unit" in data:
        u = data.get("unit")
        vs.unit = u if isinstance(u, int) and not isinstance(u, bool) else None
    if isinstance(data.get("shared"), bool):
        vs.shared = data["shared"]
    if "items" not in data:
        return vs
    raw_items = data["items"]
    if not isinstance(raw_items, list) or len(raw_items) > 60:
        abort(400, "Items must be a list (max 60).")

    existing = {i.id: i for i in vs.items}
    keep: list[SetItem] = []
    for sort, raw in enumerate(r for r in raw_items if isinstance(r, dict)):
        clean = _clean_item(raw, lang)
        item = existing.pop(raw.get("id"), None) if raw.get("id") else None
        if item is None:
            item = SetItem(char=clean["char"])
        item.char, item.zhuyin, item.meaning, item.sort = clean["char"], clean["zhuyin"], clean["meaning"], sort
        old_words = {w.id: w for w in item.words}
        new_words = []
        for wsort, wc in enumerate(clean["words"]):
            w = old_words.pop(wc["id"], None) if wc["id"] else None
            if w is None:
                w = ItemWord()
            w.word, w.zhuyin, w.meaning, w.sort = wc["word"], wc["zhuyin"], wc["meaning"], wsort
            new_words.append(w)
        item.words = new_words  # delete-orphan removes words that were dropped
        keep.append(item)
    vs.items = keep  # delete-orphan removes items that were dropped
    return vs


def create_set(owner_id: int, data: dict) -> VocabSet:
    lang = data.get("lang", "zh")
    if lang not in LANGS:
        abort(400, "lang must be 'zh', 'en' or 'ja'.")
    vs = VocabSet(owner_id=owner_id, title="未命名", lang=lang)
    db.session.add(vs)
    apply_set(vs, data)
    return vs
