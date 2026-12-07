"""Build app/data/cedict.tsv.gz from CC-CEDICT (CC BY-SA 4.0, https://cc-cedict.org/).

Usage:  python scripts/build_cedict.py path/to/cedict_ts.u8
Download: https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip

Keeps entries of 1–4 Traditional characters and trims each definition to a short child-friendly gloss
(first one or two everyday senses; drops surnames, "variant of", classifiers, cross-references).
Output lines: traditional <TAB> zhuyin (space separated, Taiwan neutral-tone style) <TAB> gloss.
This file is a modified version of CC-CEDICT and is shared under the same licence (see app/data/README.md).
"""
from __future__ import annotations

import gzip
import re
import sys
from pathlib import Path

from pypinyin.contrib.tone_convert import tone2_to_tone
from pypinyin.style.bopomofo import BopomofoConverter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.zhuyin import normalise  # noqa: E402

LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/$")
SKIP = re.compile(
    r"^(surname|(old |archaic |Japanese |erhua |ancient )?variant of|see |CL:|used in|abbr\. for|also pr\.|"
    r"also written|Taiwan pr\.|pr\. |unofficial|old name for|\(old\)|\(archaic\)|\(Cantonese\)|\(dialect\)|"
    r"\(Internet slang\)|\(slang\)|radical in Chinese characters|Kangxi radical|component in Chinese)",
    re.I)
PREFIX = re.compile(r"^\((bound form|literary|coll\.|formal|lit\.|fig\.|math\.|physics|chemistry)\)\s*", re.I)
HAN = re.compile(r"^[㐀-鿿豈-﫿]{1,4}$")
_bpmf = BopomofoConverter()


def to_zhuyin(pinyin: str) -> str:
    out = []
    for syl in pinyin.lower().replace("u:", "v").split():
        if not re.fullmatch(r"[a-zv]+[1-5]", syl):
            return ""  # letters, punctuation, etc.
        out.append(normalise(_bpmf.to_bopomofo(tone2_to_tone(syl))))  # tone 5 → ˙ (moved to the front)
    return " ".join(out)


def gloss(defs: str) -> str:
    senses = []
    for d in defs.split("/"):
        d = d.strip()
        if not d or SKIP.match(d):
            continue
        d = PREFIX.sub("", d)
        d = re.sub(r"\[[^\]]*\]", "", d)              # [pin1 yin1] annotations
        d = re.sub(r"\s*\((CL|also):[^)]*\)", "", d)   # (CL:座) classifier notes
        d = re.sub(r"(\S+)\|\S+", r"\1", d)            # 國|国 → 國
        d = re.sub(r"\s+", " ", d).strip(" ;,")
        if not d or d in senses:
            continue
        if senses and len("; ".join(senses + [d])) > 40:
            break
        senses.append(d)
        if len(senses) == 2:
            break
    return "; ".join(senses)


def main(src: str, dest: str = "app/data/cedict.tsv.gz") -> None:
    rows: dict[tuple[str, str], str] = {}
    proper: dict[tuple[str, str], str] = {}
    for line in Path(src).read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if not m or not HAN.match(m.group(1)):
            continue
        trad, _, pinyin, defs = m.groups()
        zy, g = to_zhuyin(pinyin), gloss(defs)
        if not zy or not g:
            continue
        key = (trad, zy)
        # Capitalised pinyin = proper noun (places, people); only keep one if nothing else exists.
        target = proper if pinyin[:1].isupper() else rows
        target.setdefault(key, g)
    common = {trad for trad, _ in rows}
    for key, g in proper.items():
        if key[0] not in common:
            rows[key] = g
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(dest, "wt", encoding="utf-8", compresslevel=9) as f:
        for (trad, zy), g in rows.items():
            f.write(f"{trad}\t{zy}\t{g}\n")
    print(f"{len(rows)} entries -> {dest}")


if __name__ == "__main__":
    main(*sys.argv[1:])
