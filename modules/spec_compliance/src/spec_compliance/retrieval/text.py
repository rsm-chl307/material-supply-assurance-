"""Tokenizer shared by BM25 and the lexical evaluation (deterministic, language-agnostic).

ASCII / Latin runs become lower-case word tokens (decimal points kept, e.g. ``3.2``); every CJK
character is a unigram and every adjacent CJK pair a bigram, so Traditional Chinese queries can
match without a segmenter. No stemming (proposal §4: ``simple`` configuration).
"""

from __future__ import annotations

import re
import unicodedata

_WORD = re.compile(r"[0-9a-z]+(?:\.[0-9]+)?")
_CJK = re.compile(r"[㐀-䶿一-鿿豈-﫿]+")


def tokenize(text: str) -> list[str]:
    s = unicodedata.normalize("NFKC", text).lower()
    tokens = _WORD.findall(s)
    for run in _CJK.findall(s):
        tokens.extend(run)
        tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens
