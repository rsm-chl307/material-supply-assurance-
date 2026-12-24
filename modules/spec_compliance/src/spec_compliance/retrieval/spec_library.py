"""Internal specification library: exact lookup, search for a specification, search for clauses.

ADR-044. Three rules are enforced here and do not depend on a search score:

* a part number is looked up exactly; an unknown number is never replaced by a similar one;
* only revisions in force on the given day are searched;
* clauses come only from the chosen specification and the standards it refers to.

A search result is a list of candidates. Choosing the specification is left to a person.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from spec_compliance.retrieval.bm25 import Bm25Index
from spec_compliance.retrieval.fusion import rrf

METHODS = ("bm25", "dense", "hybrid")
_REFERENCE = re.compile(r"\bCS-\d{4}\b")

Embed = Callable[[Sequence[str]], list[list[float]]]


@dataclass(frozen=True, slots=True)
class Clause:
    doc: str  # revision key, e.g. "PS-40055@B"
    no: str
    heading: str
    text: str
    title: str

    @property
    def key(self) -> str:
        return f"{self.doc}#{self.no}"


@dataclass(frozen=True, slots=True)
class Revision:
    key: str
    doc_id: str
    rev: str
    kind: str
    title: str
    effective_from: date
    valid_to: date | None
    references: tuple[str, ...]
    clauses: tuple[Clause, ...]
    part_no: str | None = None
    requirements: tuple[dict[str, Any], ...] = ()

    def in_force(self, day: date) -> bool:
        return self.effective_from <= day and (self.valid_to is None or day < self.valid_to)

    def clause(self, no: str) -> Clause:
        return next(c for c in self.clauses if c.no == no)


@dataclass(frozen=True, slots=True)
class Lookup:
    status: str  # "IN_FORCE" | "NO_REVISION_IN_FORCE" | "UNKNOWN_PART"
    part_no: str | None = None
    revision: str | None = None


def normalize_part_no(text: str) -> str:
    """Letter case, full-width characters, spaces and separators do not matter; digits do."""
    return re.sub(r"[\s\-_./]+", "", unicodedata.normalize("NFKC", text)).upper()


@dataclass(slots=True)
class SpecLibrary:
    revisions: dict[str, Revision]
    _parts: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def load(root: Path) -> SpecLibrary:
        manifest = json.loads((root / "manifest.json").read_text("utf-8"))
        if manifest.get("evidence_class") != "SYNTHETIC":
            raise ValueError("only the SYNTHETIC library may be loaded (ADR-044)")
        revisions: dict[str, Revision] = {}
        for name in ("standards", "specifications"):
            for line in (root / f"library/{name}.jsonl").read_text("utf-8").splitlines():
                r = json.loads(line)
                if r["key"] in revisions:
                    raise ValueError(f"duplicate revision {r['key']}")
                revisions[r["key"]] = Revision(
                    key=r["key"],
                    doc_id=r["doc_id"],
                    rev=r["rev"],
                    kind=r["kind"],
                    title=r["title"],
                    effective_from=date.fromisoformat(r["effective_from"]),
                    valid_to=date.fromisoformat(r["valid_to"]) if r["valid_to"] else None,
                    references=tuple(r["references"]),
                    clauses=tuple(
                        Clause(r["key"], c["no"], c["heading"], c["text"], r["title"])
                        for c in r["clauses"]
                    ),
                    part_no=r.get("part_no"),
                    requirements=tuple(r.get("requirements", ())),
                )
        lib = SpecLibrary(revisions)
        for rev in revisions.values():
            if rev.part_no:
                known = lib._parts.setdefault(normalize_part_no(rev.part_no), rev.part_no)
                if known != rev.part_no:
                    raise ValueError(f"{known} and {rev.part_no} cannot be told apart")
        return lib

    def _one_in_force(self, found: list[Revision], what: str) -> Revision | None:
        if len(found) > 1:
            raise ValueError(f"{what}: more than one revision in force")
        return found[0] if found else None

    def lookup(self, text: str, day: date) -> Lookup:
        part_no = self._parts.get(normalize_part_no(text))
        if part_no is None:
            return Lookup("UNKNOWN_PART")
        rev = self._one_in_force(
            [r for r in self.revisions.values() if r.part_no == part_no and r.in_force(day)],
            part_no,
        )
        if rev is None:
            return Lookup("NO_REVISION_IN_FORCE", part_no)
        return Lookup("IN_FORCE", part_no, rev.key)

    def specifications(self, day: date) -> list[Revision]:
        return [r for r in self.revisions.values() if r.part_no and r.in_force(day)]

    def standard(self, doc_id: str, day: date) -> Revision:
        rev = self._one_in_force(
            [r for r in self.revisions.values() if r.doc_id == doc_id and r.in_force(day)], doc_id
        )
        if rev is None:
            raise ValueError(f"{doc_id}: no revision in force")
        return rev

    def _follow(self, doc_ids: Sequence[str], day: date) -> list[Revision]:
        out: dict[str, Revision] = {}
        todo = list(doc_ids)
        while todo:
            rev = self.standard(todo.pop(0), day)
            if rev.key not in out:
                out[rev.key] = rev
                todo += rev.references
        return list(out.values())

    def scope(
        self, spec: Revision, day: date, requirement_clause: str | None = None
    ) -> list[Clause]:
        """Clauses that may be cited for a specification. With ``requirement_clause`` only the
        standards named in that clause (and what they refer to) are kept beside the
        specification itself, so standards of other items cannot be cited by mistake."""
        if requirement_clause is None:
            refs: Sequence[str] = spec.references
        else:
            named = _REFERENCE.findall(spec.clause(requirement_clause).text)
            refs = [r for r in named if r in spec.references]
        return [c for r in (spec, *self._follow(refs, day)) for c in r.clauses]


def card(rev: Revision) -> str:
    """Short description of a specification: title and characteristics of the part."""
    described = next(c.text for c in rev.clauses if c.text.startswith("Characteristics"))
    return f"{rev.title}\n{described}"


@dataclass(frozen=True, slots=True)
class Chunk:
    """Search unit. It always names its clauses, so a citation stays exact to the clause."""

    key: str
    text: str
    clauses: tuple[Clause, ...]


def chunks(clauses: Sequence[Clause], kind: str) -> list[Chunk]:
    """``CLAUSE``: text only. ``CLAUSE_WITH_TITLE``: heading in front, for a standard also its
    title. ``SECTION``: all clauses of one section together, with the same lead."""
    if kind == "CLAUSE":
        return [Chunk(c.key, c.text, (c,)) for c in clauses]
    if kind == "CLAUSE_WITH_TITLE":
        return [Chunk(c.key, f"{_lead(c)}: {c.text}", (c,)) for c in clauses]
    if kind != "SECTION":
        raise ValueError(f"unknown chunk kind {kind!r}")
    groups: dict[str, list[Clause]] = {}
    for c in clauses:
        groups.setdefault(f"{c.doc}#{c.no.split('.')[0]}", []).append(c)
    return [
        Chunk(k, "\n".join([_lead(g[0]), *(f"{c.no} {c.text}" for c in g)]), tuple(g))
        for k, g in groups.items()
    ]


def _lead(c: Clause) -> str:
    return c.heading if c.doc.startswith("PS-") else f"{c.title} > {c.heading}"


def rank(
    query: str,
    docs: Sequence[tuple[str, str]],
    method: str,
    embed: Embed | None,
    *,
    index: Bm25Index | None = None,
    vectors: Any = None,
) -> list[str]:
    """Document keys, best first. BM25 leaves out documents without a common word.

    ``index`` and ``vectors`` (one row per document) avoid work when many queries are asked."""
    import numpy as np

    if method not in METHODS:
        raise ValueError(f"unknown method {method!r}")
    lexical: list[str] = []
    dense: list[str] = []
    if method != "dense":
        lexical = [s.key for s in (index or Bm25Index(docs)).search(query)]
    if method != "bm25":
        if embed is None:
            raise ValueError(f"{method} needs an embedding model")
        if vectors is None:
            vectors = embed([t for _, t in docs])
        scores = np.asarray(vectors) @ np.asarray(embed([query])[0])
        order = sorted(range(len(docs)), key=lambda i: (-float(scores[i]), docs[i][0]))
        dense = [docs[i][0] for i in order]
    return lexical if method == "bm25" else dense if method == "dense" else rrf([lexical, dense])
