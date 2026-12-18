"""Tokenizer shared by indexing and querying.

Kept deliberately simple and mirrored 1:1 in docs/assets/js/bm25.js so the
browser search on GitHub Pages returns the same ranking as Python.
"""
from __future__ import annotations

import re
from typing import List

from .util import fold_accents

STOPWORDS = set("""
a an and are as at be but by for from has have in into is it its of on or that the
their there these this to was were will with without which who whom whose what when
where why how than then so such very can could should would may might must also
piece pieces work works music musical piano solo composition compositions
""".split())
# NOTE: "piece/piano/work" are stopwords because *every* document is a solo
# piano work -- they carry no discriminating information in this collection.

_TOKEN = re.compile(r"[a-z0-9_]+")


def stem(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokenize(text: str) -> List[str]:
    text = fold_accents(text or "").lower().replace("'", " ")
    return [stem(t) for t in _TOKEN.findall(text) if t not in STOPWORDS]
