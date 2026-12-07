# app/data

`cedict.tsv.gz` is a trimmed, modified version of **CC-CEDICT** (https://cc-cedict.org/), published by MDBG,
based on CEDICT © 1997, 1998 Paul Andrew Denisowski. It is licensed under the
[Creative Commons Attribution-ShareAlike 4.0 International License](https://creativecommons.org/licenses/by-sa/4.0/),
and this derived file is shared under the same licence.

Changes: kept entries of 1–4 Traditional characters; converted pinyin to zhuyin; shortened each
definition to one or two everyday senses (dropping surnames, variants, classifiers and cross-references).

Rebuild with a fresh download:

```
python scripts/build_cedict.py path/to/cedict_ts.u8
```

Download: https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip
