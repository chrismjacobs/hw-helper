"""Default per-student settings (CLAUDE.md §7) and validated merging of partial updates."""
from copy import deepcopy

DEFAULT_SETTINGS = {
    "colors": {"stroke": "#e8770e", "outline": "#d9d3c4", "drawing": "#2f7d5a",
               "paper": "#fffdf6", "highlight": "#ff9a1f", "accent": "#2f7d5a", "theme": "light"},
    "strictness": "normal",  # gentle | normal | test
    "hint_after_misses": 3,  # 0 = never
    "write_mode": {"show_meaning": True, "faint_outline": False},
    "stars": {"three": 0, "two_max_slips_per_char": 3},
    "unlock_write_after_trace": False,
    "test_only": False,  # pure test: 寫 only, no 看/描, no faint outline (hints follow hint_after_misses)
    "sound": True,
    "handedness": "right",  # right: boards left, coach right · left: mirrored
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
        if src.get("handedness") in ("right", "left"):
            out["handedness"] = src["handedness"]
    return out
