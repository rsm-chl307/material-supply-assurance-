"""Find the names of all items of a material in a text, the longest name first."""

from __future__ import annotations

import re
from collections.abc import Iterable

from spec_compliance.v3.register import SCRIPT_CHANGE, CtqSpec, skeleton

NAME = "\x01"  # stands for the name of an item in a masked text


def raw_end(text: str, sk_end: int) -> int:
    """Map an end offset in the skeleton back to ``text`` (skeleton folds runs of separators)."""
    sk = 0
    i = 0
    prev_sep = True  # the skeleton is stripped: leading separators do not count
    while i < len(text) and sk < sk_end:
        ch = text[i]
        sep = bool(re.match(r"[\s\-_.:;,()/\[\]]", ch))
        if sep:
            if not prev_sep:
                sk += 1
            prev_sep = True
        else:
            if not prev_sep and SCRIPT_CHANGE.match(text, i):  # the skeleton has a space here
                sk += 1
                if sk >= sk_end:
                    break
            if text[i : i + 2].lower() == "rn":
                i += 1
            sk += 1
            prev_sep = False
        i += 1
    return i


class Names:
    def __init__(self, ctqs: Iterable[CtqSpec]) -> None:
        owners: dict[str, set[str]] = {}
        for c in ctqs:
            for alias in c.aliases:
                if sk := skeleton(alias):
                    owners.setdefault(sk, set()).add(c.ctq_id)
        self._masked: dict[str, tuple[str, set[frozenset[str]]]] = {}
        self._aliases = [
            (sk, re.compile(rf"(?<!\S){re.escape(sk)}(?!\S)"), frozenset(ids))
            for sk, ids in sorted(owners.items(), key=lambda x: -len(x[0]))
        ]

    def find(self, text: str) -> list[tuple[int, int, frozenset[str]]]:
        """(start, end, items with that name). Two items may share a name ("Dimension")."""
        sk = skeleton(text)
        taken: list[tuple[int, int, frozenset[str]]] = []
        for alias, pattern, ids in self._aliases:
            if alias not in sk:
                continue
            for m in pattern.finditer(sk):
                if all(m.end() <= s or m.start() >= e for s, e, _ in taken):
                    taken.append((m.start(), m.end(), ids))
        out = []
        for s, e, ids in taken:
            start = raw_end(text, s)
            while start < len(text) and re.match(r"[\s\-_.:;,()/\[\]]", text[start]):
                start += 1
            out.append((start, raw_end(text, e), ids))
        return out

    def mask(self, text: str) -> tuple[str, set[frozenset[str]]]:
        """(text with the names replaced, items named). Kept per text: rows are asked for often."""
        if (known := self._masked.get(text)) is None:
            found = self.find(text)
            masked = text
            for s, e, _ in found:
                masked = masked[:s] + NAME * (e - s) + masked[e:]
            known = self._masked[text] = (masked, {ids for _, _, ids in found})
        return known
