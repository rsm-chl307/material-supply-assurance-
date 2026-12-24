"""Search questions with answers computed from the part attributes.

* ``lookup``: part numbers as people type them, plus unknown and withdrawn numbers.
* ``description``: some attributes of a part in English or Traditional Chinese. The answer is
  every part in force whose attributes match **all** stated ones, computed from the attribute
  table and never from a search result. A question is only kept if one to three parts match.

The three splits use different parts, sentence patterns and wordings. ``final`` must stay unread
by whoever chooses the method until the one final run.
"""

from __future__ import annotations

from typing import Any

from synthetic_data.rng import rng_for
from synthetic_data.spec_library.library import Library
from synthetic_data.spec_library.parts import BY_PREFIX, SPLITS, Part

PER_PART_AND_LANGUAGE = 3
MAX_MATCHES = 3

TEMPLATES: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "dev": (
            "{noun}, {attrs}",
            "I need {noun}: {attrs}",
            "Find the specification for {noun} with {attrs}",
        ),
        "check": (
            "Which spec applies to {noun} ({attrs})?",
            "{attrs} - {noun}",
            "Looking for {noun}; {attrs}",
        ),
        "final": (
            "We are about to order {noun}. Requirements: {attrs}. Which document do we use?",
            "Please show the current requirements for {noun}, {attrs}",
            "{noun} for a new supplier, {attrs}",
        ),
    },
    "zh": {
        "dev": ("{noun},{attrs}", "我要找{noun}:{attrs}", "請找出{noun}的規格,{attrs}"),
        "check": ("{attrs}的{noun}適用哪份規格?", "{noun} {attrs}", "想查{noun},條件是{attrs}"),
        "final": (
            "準備下單{noun},需求是{attrs},該用哪一份文件?",
            "請給我{noun}目前有效的要求,{attrs}",
            "有新供應商要報價{noun},{attrs}",
        ),
    },
}
JOIN = {"en": ", ", "zh": "、"}


def _in_force(lib: Library) -> list[Part]:
    return [p for p in lib.parts.values() if lib.spec_for(p.part_no)]


def matching(parts: list[Part], prefix: str, stated: dict[str, str]) -> list[str]:
    return sorted(
        p.part_no
        for p in parts
        if p.prefix == prefix and all(p.attributes.get(k) == v for k, v in stated.items())
    )


def build_descriptions(seed: int, lib: Library) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in SPLITS}
    pool = _in_force(lib)
    for part in pool:
        fam = BY_PREFIX[part.prefix]
        si = SPLITS.index(part.split)
        seen: set[tuple[str, ...]] = set()
        for n in range(PER_PART_AND_LANGUAGE):
            rng = rng_for(seed, "question", part.part_no, str(n))
            # The same attributes are asked in both languages, so the languages are comparable.
            order = rng.sample(sorted(part.attributes), len(part.attributes))
            size = 2
            while len(
                matching(pool, part.prefix, {k: part.attributes[k] for k in order[:size]})
            ) > (1 if n else MAX_MATCHES) and size < len(order):
                size += 1
            names = order[:size]
            if tuple(sorted(names)) in seen and size < len(order):
                names = order[: size + 1]
            seen.add(tuple(sorted(names)))
            stated = {k: part.attributes[k] for k in names}
            gold = matching(pool, part.prefix, stated)
            if not 1 <= len(gold) <= MAX_MATCHES:
                raise ValueError(f"{part.part_no}: {len(gold)} matches")
            for lang in ("en", "zh"):
                words = []
                for k, v in stated.items():
                    value = fam.attribute(k).value(v)
                    words.append((value.en if lang == "en" else value.zh)[si])
                noun = (fam.nouns_en if lang == "en" else fam.nouns_zh)[si]
                text = TEMPLATES[lang][part.split][n].format(
                    noun=noun, attrs=JOIN[lang].join(words)
                )
                out[part.split].append(
                    {
                        "query_id": f"D-{part.part_no}-{n + 1}-{lang}",
                        "split": part.split,
                        "language": lang,
                        "text": text,
                        "asked_part": part.part_no,
                        "stated": stated,
                        "gold_parts": gold,
                    }
                )
    return out


def build_lookups(seed: int, lib: Library) -> list[dict[str, Any]]:
    """Part numbers in the forms people type. ``expected`` is the revision in force or null."""
    out = []
    full = str.maketrans("0123456789-", "".join(chr(ord(x) + 0xFEE0) for x in "0123456789-"))
    for p in lib.parts.values():
        spec = lib.spec_for(p.part_no)
        n = p.part_no
        forms = {
            "EXACT": n,
            "LOWER_CASE": n.lower(),
            "SPACES": f" {n.replace('-', ' ')} ",
            "NO_SEPARATOR": n.replace("-", ""),
            "FULL_WIDTH": n.translate(full),
        }
        for form, text in forms.items():
            out.append(
                {
                    "query_id": f"L-{n}-{form}",
                    "text": text,
                    "form": form,
                    "part_no": n,
                    "expected": spec.key if spec else None,
                    "reason": "IN_FORCE" if spec else "NO_REVISION_IN_FORCE",
                }
            )
    rng = rng_for(seed, "unknown-numbers")
    known = {n.replace("-", "") for n in lib.parts}
    while sum(q["form"] == "UNKNOWN" for q in out) < 40:
        base = rng.choice(sorted(lib.parts))
        i = rng.choice([k for k, ch in enumerate(base) if ch.isdigit()])
        text = base[:i] + str((int(base[i]) + rng.randint(1, 9)) % 10) + base[i + 1 :]
        if text.replace("-", "") in known or any(q["text"] == text for q in out):
            continue
        out.append(
            {
                "query_id": f"L-UNKNOWN-{text}",
                "text": text,
                "form": "UNKNOWN",
                "part_no": None,
                "expected": None,
                "reason": "UNKNOWN_PART",
            }
        )
    return out


def build_clause_questions(lib: Library) -> list[dict[str, Any]]:
    """One case per test item of every specification in force, with the clauses that decide it."""
    out = []
    for p in _in_force(lib):
        spec = lib.spec_for(p.part_no)
        assert spec is not None
        for ctq_id in spec.modes:
            r = lib.resolve(spec, ctq_id)
            out.append(
                {
                    "case_id": f"C-{p.part_no}-{ctq_id}",
                    "split": p.split,
                    "spec_key": spec.key,
                    "ctq_id": ctq_id,
                    "source": r.source,
                    "conditions": r.facets,
                    "acceptance": list(r.acceptance) if r.acceptance else None,
                    "gold": [list(g) for g in r.gold()],
                    "supporting": [list(g) for g in r.supporting],
                }
            )
    return out
