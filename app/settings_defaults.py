"""Default per-student settings (CLAUDE.md §7) and validated merging of partial updates."""
from copy import deepcopy

DEFAULT_SETTINGS = {
    "colors": {"stroke": "#e8770e", "outline": "#d9d3c4", "drawing": "#2f7d5a",
               "paper": "#fffdf6", "highlight": "#ff9a1f", "accent": "#2f7d5a", "theme": "light"},
    "strictness": "normal",  # gentle | normal | test
    # Words: char = a character written within the 3-star slips is kept, Again redoes only the
    # others · word = the whole word again, in one go
    "word_strictness": "char",
    "hint_after_misses": 3,  # 0 = never
    "write_mode": {"show_meaning": True, "faint_outline": False},
    "stars": {"three": 0, "two_max_slips_per_char": 3},
    "unlock_write_after_trace": False,
    "test_only": False,  # pure test: 寫 only, no 看/描, no faint outline (hints follow hint_after_misses)
    "sound": True,
    # 測驗 Test screen: a Bubble Blaster round after every `every` correct (3 stars, first try or after Again) · 0 = off
    # prices: Bubble Blaster shop, in Homework Quest rings (bought at the start of a test, see api/shop.py)
    "reward_game": {"every": 3, "seconds": 90, "prices": {"bomb": 50, "shield": 60, "time": 80}},
    "handedness": "right",  # right: boards left, coach right · left: mirrored
    # English spelling (one Scribble box per letter). hint_after_misses also applies per letter.
    "spelling": {
        "case": "fix",       # fix: wrong capital/small letter is corrected (amber), no slip · count: a slip
        "feedback": "each",  # each: check every letter as it is written · end: check on Done
        "spare": 0,          # extra empty boxes with feedback 'end', so the length is not given away
        "voice": "en-GB",    # en-GB | en-US read-aloud voice
        "show_meaning": True,  # show the Chinese meaning while spelling
    },
}

_HEX = set("0123456789abcdefABCDEF")


def _valid_hex(v) -> bool:
    return isinstance(v, str) and len(v) == 7 and v[0] == "#" and all(c in _HEX for c in v[1:])


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def merge_settings(base: dict | None, update: dict | None = None) -> dict:
    """Defaults, then `base`, then `update`; unknown keys and invalid values are dropped."""
    out = deepcopy(DEFAULT_SETTINGS)
    for src in (base or {}, update or {}):
        colors = src.get("colors") or {}
        for k in ("stroke", "outline", "drawing", "paper", "highlight", "accent"):
            if _valid_hex(colors.get(k)):
                out["colors"][k] = colors[k]
        if colors.get("theme") in ("light", "dark"):
            out["colors"]["theme"] = colors["theme"]
        if src.get("strictness") in ("gentle", "normal", "test"):
            out["strictness"] = src["strictness"]
        if src.get("word_strictness") in ("char", "word"):
            out["word_strictness"] = src["word_strictness"]
        if _is_int(src.get("hint_after_misses")) and 0 <= src["hint_after_misses"] <= 10:
            out["hint_after_misses"] = src["hint_after_misses"]
        wm = src.get("write_mode") or {}
        for k in ("show_meaning", "faint_outline"):
            if isinstance(wm.get(k), bool):
                out["write_mode"][k] = wm[k]
        st = src.get("stars") or {}
        for k in ("three", "two_max_slips_per_char"):
            if _is_int(st.get(k)) and 0 <= st[k] <= 20:
                out["stars"][k] = st[k]
        for k in ("unlock_write_after_trace", "test_only", "sound"):
            if isinstance(src.get(k), bool):
                out[k] = src[k]
        rg = src.get("reward_game") or {}
        if _is_int(rg.get("every")) and 0 <= rg["every"] <= 20:
            out["reward_game"]["every"] = rg["every"]
        if _is_int(rg.get("seconds")) and 30 <= rg["seconds"] <= 600:
            out["reward_game"]["seconds"] = rg["seconds"]
        pr = rg.get("prices") or {}
        for k in ("bomb", "shield", "time"):
            if _is_int(pr.get(k)) and 1 <= pr[k] <= 10000:
                out["reward_game"]["prices"][k] = pr[k]
        if src.get("handedness") in ("right", "left"):
            out["handedness"] = src["handedness"]
        sp = src.get("spelling") or {}
        if sp.get("case") in ("fix", "count"):
            out["spelling"]["case"] = sp["case"]
        if sp.get("feedback") in ("each", "end"):
            out["spelling"]["feedback"] = sp["feedback"]
        if _is_int(sp.get("spare")) and 0 <= sp["spare"] <= 3:
            out["spelling"]["spare"] = sp["spare"]
        if sp.get("voice") in ("en-GB", "en-US"):
            out["spelling"]["voice"] = sp["voice"]
        if isinstance(sp.get("show_meaning"), bool):
            out["spelling"]["show_meaning"] = sp["show_meaning"]
    return out
