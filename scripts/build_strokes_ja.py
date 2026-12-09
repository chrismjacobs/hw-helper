"""Build self-hosted Japanese stroke data (kanji + kana) from AnimCJK, in Hanzi Writer format.

    python scripts/build_strokes_ja.py              # download AnimCJK (pinned commit) and build
    python scripts/build_strokes_ja.py --src DIR    # use graphics*.txt files already downloaded

Writes data/strokes-ja/<char>.json = {"strokes": [...], "medians": [...], "tw": ...}.
"tw" compares each kanji with AnimCJK's Taiwan (ZhHant) data, so the app can tell a child who
already writes Traditional Chinese whether she already knows the strokes:
    same   same strokes, same order        -> 你會寫 (already known)
    order  same strokes, different order    (王 田 馬: Japan writes them differently)
    count  different number of strokes      (艹 3 vs 4, 辶 3 vs 4)
    shape  same order, glyph a little different
    new    not in the Taiwan data           (国 学 気: Japanese-only forms)
Kana have no "tw".

AnimCJK (github.com/parsimonhi/animCJK): graphics files under the Arphic Public License; kana
also LGPL. The licence text is copied next to the data.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMIT = "5bcfadee2ecdea8f87bea22fef6985017b116191"
BASE = f"https://raw.githubusercontent.com/parsimonhi/animCJK/{COMMIT}/"
FILES = ("graphicsJa.txt", "graphicsJaKana.txt", "graphicsZhHant.txt", "licenses/COPYING.txt")


def fetch(src: Path | None, name: str) -> str:
    if src:
        return (src / Path(name).name).read_text(encoding="utf-8")
    print("downloading", name, file=sys.stderr)
    with urllib.request.urlopen(BASE + name, timeout=120) as r:
        return r.read().decode("utf-8")


def rows(text: str) -> dict[str, dict]:
    out = {}
    for line in text.splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["character"]] = r
    return out


def merge_pieces(r: dict) -> dict:
    """AnimCJK splits a self-crossing stroke (あ ぬ の め …) into outline pieces that share the
    same median tail. Hanzi Writer needs one stroke per pen stroke, so join them back."""
    strokes, medians = [], []
    for s, m in zip(r["strokes"], r["medians"]):
        if medians and len(m) >= 2 and m[-2:] == medians[-1][-2:]:
            strokes[-1] += " " + s
            continue
        strokes.append(s)
        medians.append(m)
    return {"strokes": strokes, "medians": medians}


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def compare_tw(ja: dict, tw: dict | None) -> str:
    if tw is None:
        return "new"
    a, b = ja["medians"], tw["medians"]
    if not a or len(a) != len(b):
        return "count" if a else "new"
    cost = lambda x, y: _d(x[0], y[0]) + _d(x[-1], y[-1])  # noqa: E731
    match = [min(range(len(b)), key=lambda j: cost(x, b[j])) for x in a]
    if match == list(range(len(a))):
        return "same" if max(cost(x, y) for x, y in zip(a, b)) < 400 else "shape"
    return "order" if sorted(match) == list(range(len(b))) else "shape"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, help="folder with AnimCJK graphics*.txt (skip download)")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "strokes-ja")
    args = ap.parse_args()

    kanji = rows(fetch(args.src, "graphicsJa.txt"))
    kana = rows(fetch(args.src, "graphicsJaKana.txt"))
    taiwan = {c: merge_pieces(r) for c, r in rows(fetch(args.src, "graphicsZhHant.txt")).items()}
    try:
        licence = fetch(args.src, "licenses/COPYING.txt")
    except OSError:
        licence = "See https://github.com/parsimonhi/animCJK/tree/master/licenses"

    args.out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for c, r in kanji.items():
        if len(c) != 1:
            continue
        d = merge_pieces(r)
        d["tw"] = compare_tw(d, taiwan.get(c))
        counts[d["tw"]] = counts.get(d["tw"], 0) + 1
        (args.out / f"{c}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for c, r in kana.items():
        if len(c) == 1:
            (args.out / f"{c}.json").write_text(json.dumps(merge_pieces(r), ensure_ascii=False, separators=(",", ":")),
                                               encoding="utf-8")
    (args.out / "LICENSE-AnimCJK.txt").write_text(f"AnimCJK {COMMIT}\nhttps://github.com/parsimonhi/animCJK\n\n{licence}",
                                                  encoding="utf-8")
    print(f"wrote {len(kanji)} kanji {counts} and {len(kana)} kana to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
