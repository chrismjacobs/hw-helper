"""Small fixes to a character's stroke data, saved as a char_overrides row (`flask strokes adjust`).

hanzi-writer-data follows mainland glyph shapes. Some Taiwan textbook shapes differ only in the
angle of a stroke: e.g. the flesh radical ⺼ on the left (腳 腿 胖 肚) writes its two inner strokes as
a dot slanting down (點) and a rising tick (挑), where the data has two flat lines. Rotating those
strokes (outline and median together, so animation, outline and Pencil checking all agree) about
their starting point keeps them joined to the stroke they start from.

Coordinates are Make Me a Hanzi's: a 1024 box, y up (the SVG is drawn with a flip).
"""
from __future__ import annotations

import copy
import math
import re

TOKEN = re.compile(r"[A-Za-z]|-?\d+(?:\.\d+)?")


def _transform_path(path: str, f) -> str:
    """Apply f(x, y) -> (x, y) to every point of an absolute M/L/Q/C/Z path."""
    out, nums = [], []
    for tok in TOKEN.findall(path):
        if tok.isalpha():
            if tok not in "MLQCZ":
                raise ValueError(f"unsupported path command {tok!r}")
            out.append(tok)
            continue
        nums.append(float(tok))
        if len(nums) == 2:
            x, y = f(*nums)
            out.append(f"{round(x)} {round(y)}")
            nums = []
    if nums:
        raise ValueError("odd number of coordinates in path")
    return " ".join(out)


def rotate_strokes(data: dict, angles: dict[int, float]) -> dict:
    """A copy of `data` with stroke n (1-based) rotated by angles[n] degrees about the start of its
    median: positive turns anticlockwise (the right end rises), negative clockwise (it drops)."""
    new = copy.deepcopy(data)
    for n, deg in angles.items():
        i = n - 1
        if not 0 <= i < len(new["strokes"]):
            raise ValueError(f"stroke {n} does not exist (the character has {len(new['strokes'])})")
        cx, cy = new["medians"][i][0]
        a = math.radians(deg)
        cos, sin = math.cos(a), math.sin(a)

        def f(x, y, cx=cx, cy=cy, cos=cos, sin=sin):
            dx, dy = x - cx, y - cy
            return cx + dx * cos - dy * sin, cy + dx * sin + dy * cos

        new["strokes"][i] = _transform_path(new["strokes"][i], f)
        new["medians"][i] = [[round(p[0]), round(p[1])] for p in (f(x, y) for x, y in new["medians"][i])]
    return new


def reorder_strokes(data: dict, order: list[int]) -> dict:
    """A copy of `data` with its strokes in a new order. `order` lists the standard (1-based) stroke
    numbers in the order the textbook writes them, e.g. [1, 3, 2, 4] for 升 (撇 撇 橫 豎). Outlines,
    medians and the radical's stroke indexes move together."""
    n = len(data["strokes"])
    if sorted(order) != list(range(1, n + 1)):
        raise ValueError(f"--order must list each of the {n} strokes once (1..{n})")
    new = copy.deepcopy(data)
    new["strokes"] = [data["strokes"][k - 1] for k in order]
    new["medians"] = [data["medians"][k - 1] for k in order]
    if "radStrokes" in data:
        pos = {k - 1: i for i, k in enumerate(order)}  # old index -> new index
        new["radStrokes"] = sorted(pos[i] for i in data["radStrokes"])
    return new


def preview_svg(before: dict, after: dict, changed: set[int], label: str = "") -> str:
    """Side-by-side SVG (before | after), changed strokes in orange, medians as thin lines."""
    def glyph(d, dx):
        parts = []
        for i, path in enumerate(d["strokes"]):
            colour = "#e8770e" if i + 1 in changed else "#333"
            parts.append(f'<path d="{path}" fill="{colour}"/>')
            pts = " ".join(f"{x},{y}" for x, y in d["medians"][i])
            parts.append(f'<polyline points="{pts}" fill="none" stroke="#2f7d5a" stroke-width="6" opacity=".6"/>')
        grid = ('<rect x="0" y="-124" width="1024" height="1024" fill="#fffdf6" stroke="#d9d3c4" stroke-width="6"/>'
                '<line x1="512" y1="-124" x2="512" y2="900" stroke="#d9d3c4" stroke-dasharray="20"/>'
                '<line x1="0" y1="388" x2="1024" y2="388" stroke="#d9d3c4" stroke-dasharray="20"/>')
        return f'<g transform="translate({dx},900) scale(1,-1)">{grid}{"".join(parts)}</g>'
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -60 2100 1100" width="840">'
            f'<text x="10" y="-15" font-size="40">{label}  before | after</text>'
            f'{glyph(before, 0)}{glyph(after, 1070)}</svg>')
