"""Zhuyin suggestions via pypinyin (CLAUDE.md §8). Always shown to an adult for confirmation."""
from __future__ import annotations

from pypinyin import Style, pinyin

NEUTRAL = "˙"


def normalise(syl: str) -> str:
    """Taiwanese convention: the neutral-tone dot goes *before* the syllable (˙ㄗ)."""
    if NEUTRAL in syl:
        syl = NEUTRAL + syl.replace(NEUTRAL, "")
    return syl


def _blank(s):
    return [[""] for _ in s]


def suggest(text: str) -> list[dict]:
    """One entry per character: {char, zhuyin, options}. Phrase-aware for multi-character text;
    `options` lists every reading pypinyin knows, so polyphonic characters can be corrected."""
    chars = list(text)
    main = pinyin(text, style=Style.BOPOMOFO, errors=_blank)
    out = []
    for i, ch in enumerate(chars):
        best = normalise(main[i][0]) if i < len(main) and main[i] else ""
        alts = pinyin(ch, style=Style.BOPOMOFO, heteronym=True, errors=_blank)[0]
        options = []
        for a in [best] + [normalise(x) for x in alts]:
            if a and a not in options:
                options.append(a)
        out.append({"char": ch, "zhuyin": best, "options": options})
    return out
