"""Material family detection for an uploaded SPEC, with user confirmation (CA-061).

Owner direction 2026-12-21: after upload the system proposes the raw material the document
belongs to; the user presses confirm, or picks the right one from the registered materials.

Detection is deterministic and explainable. For each family of the CTQ register it adds up the
distinct CTQs whose names or aliases occur in the document; an alias that several families
share ("Length", "Certificate") counts 1/n, a short one counts half. The family name or one of
its words ("glass", "frame", "封装胶膜") in the title area or a heading adds a bonus. The
ranking, the matched CTQs and a confidence are returned so the user interface can say why.
Multi-material documents (module bills of materials) propose several families.

``MaterialSelection`` is the confirmation step as a small state machine with an audit trail:
PROPOSED -> CONFIRMED (user accepts) or OVERRIDDEN (user picks registered families; a later
override is allowed and recorded). Extraction must use ``selection.families`` only after the
state is final. Persistence and authentication belong to the backend; this module holds the
rules so the backend can enforce them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from spec_compliance.v3.reader import Document
from spec_compliance.v3.register import FamilySpec, skeleton

DETECTOR_VERSION = "material-detect-0.1.0"
SHORT_ALIAS = 6  # skeleton length below which an alias is ambiguous ("Type", "Bow")
TITLE_ROWS = 12  # rows treated as the title area
NAME_BONUS = 3.0  # full family name in the title area or a heading
WORD_BONUS = 2.0  # a distinctive word of the family name there
MULTI_SHARE = 0.3  # a second family scoring at least this share of the top one ...
MULTI_MIN_SCORE = 2.5  # ... and this CTQ score makes a multi-material document
GENERIC_WORDS = frozenset({"solar", "box"})  # too short or shared to name a family alone


@dataclass(frozen=True, slots=True)
class FamilyScore:
    family: str
    score: float
    ctqs: tuple[str, ...]
    name_hits: int


@dataclass(frozen=True, slots=True)
class MaterialGuess:
    proposed: tuple[str, ...]  # one family, or several for a multi-material document
    ranked: tuple[FamilyScore, ...]
    confidence: float  # top / (top + runner-up); 0 when nothing matched
    reason: str
    version: str = DETECTOR_VERSION

    def as_dict(self) -> dict[str, Any]:
        return {
            "proposed": list(self.proposed),
            "confidence": round(self.confidence, 4),
            "reason": self.reason,
            "version": self.version,
            "ranked": [
                {
                    "family": s.family,
                    "score": s.score,
                    "ctqs": list(s.ctqs),
                    "name_hits": s.name_hits,
                }
                for s in self.ranked
            ],
        }


def _contains(hay: str, needle: str) -> bool:
    return bool(needle) and re.search(rf"(?:^|\s){re.escape(needle)}(?=$|\s)", hay) is not None


def detect_material(doc: Document, register: dict[str, FamilySpec]) -> MaterialGuess:
    if not doc.text_layer or not doc.rows:
        return MaterialGuess((), (), 0.0, "no text layer: the user must choose the material")
    body = " \n ".join(skeleton(r.text) for r in doc.rows)
    title = " \n ".join(
        skeleton(r.text) for i, r in enumerate(doc.rows) if i < TITLE_ROWS or r.kind == "heading"
    )
    owners: dict[str, set[str]] = {}
    for code, fam in register.items():
        for c in fam.ctqs:
            for a in c.aliases:
                owners.setdefault(skeleton(a), set()).add(code)
    scores = []
    ctq_scores: dict[str, float] = {}
    for code, fam in register.items():
        hits: list[str] = []
        score = 0.0
        for c in fam.ctqs:
            weights = [
                (1.0 if len(k) >= SHORT_ALIAS else 0.5) / len(owners[k])
                for k in {skeleton(a) for a in c.aliases}
                if _contains(body, k)
            ]
            if weights:
                hits.append(c.ctq_id)
                score += max(weights)
        ctq_scores[code] = score
        name_hits = 0
        bonus = 0.0
        for name in (fam.label, fam.label_zh):
            n = skeleton(name or "")
            if n and (_contains(title, n) or (not n.isascii() and n in title)):
                name_hits += 1
                bonus = max(bonus, NAME_BONUS)
        if not bonus:
            words = [
                w for w in skeleton(fam.label).split() if w not in GENERIC_WORDS and len(w) > 3
            ]
            if any(_contains(title, w) for w in words):
                name_hits += 1
                bonus = WORD_BONUS
        scores.append(FamilyScore(code, round(score + bonus, 2), tuple(hits), name_hits))
    ranked = tuple(sorted(scores, key=lambda s: (-s.score, s.family)))
    if not ranked:
        return MaterialGuess((), (), 0.0, "no materials are set up")
    top = ranked[0]
    if top.score == 0:
        return MaterialGuess((), ranked, 0.0, "no CTQ or material name found")
    second = ranked[1].score if len(ranked) > 1 else 0.0
    multi = tuple(
        s.family
        for s in ranked
        if s.score >= MULTI_SHARE * top.score and ctq_scores[s.family] >= MULTI_MIN_SCORE
    )
    if len(multi) >= 2:
        return MaterialGuess(
            multi,
            ranked,
            round(top.score / (top.score + second), 4),
            f"multi-material: {len(multi)} families each with CTQ score {MULTI_MIN_SCORE}+",
        )
    confidence = top.score / (top.score + second) if top.score + second else 0.0
    return MaterialGuess(
        (top.family,),
        ranked,
        round(confidence, 4),
        f"{len(top.ctqs)} CTQs and {top.name_hits} material-name hits for {top.family}",
    )


class SelectionError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SelectionEvent:
    at: datetime
    actor: str
    action: str  # PROPOSED | CONFIRMED | OVERRIDDEN
    families: tuple[str, ...]
    note: str = ""


@dataclass(slots=True)
class MaterialSelection:
    """The user's confirmation of the detected material, with an append-only audit trail."""

    document_id: str
    registered: frozenset[str]
    state: str = "PROPOSED"
    families: tuple[str, ...] = ()
    guess: MaterialGuess | None = None
    events: list[SelectionEvent] = field(default_factory=list)

    @classmethod
    def propose(
        cls,
        document_id: str,
        guess: MaterialGuess,
        registered: set[str] | frozenset[str],
        at: datetime,
        actor: str = "system",
    ) -> MaterialSelection:
        if at.tzinfo is None:
            raise SelectionError("timestamps must carry a time zone")
        sel = cls(document_id, frozenset(registered), "PROPOSED", guess.proposed, guess)
        sel.events.append(SelectionEvent(at, actor, "PROPOSED", guess.proposed, guess.reason))
        return sel

    def confirm(self, actor: str, at: datetime) -> None:
        """The user accepts the proposal (the confirm button)."""
        self._check(actor, at)
        if self.state != "PROPOSED":
            raise SelectionError(f"cannot confirm in state {self.state}")
        if not self.families:
            raise SelectionError("nothing was detected: choose the material (override)")
        self.state = "CONFIRMED"
        self.events.append(SelectionEvent(at, actor, "CONFIRMED", self.families))

    def override(
        self, actor: str, families: list[str] | tuple[str, ...], at: datetime, note: str = ""
    ) -> None:
        """The user picks the material(s) from the registered list; allowed again later."""
        self._check(actor, at)
        chosen = tuple(dict.fromkeys(families))
        if not chosen:
            raise SelectionError("choose at least one material")
        unknown = [f for f in chosen if f not in self.registered]
        if unknown:
            raise SelectionError(f"not a registered material: {unknown}")
        self.state = "OVERRIDDEN"
        self.families = chosen
        self.events.append(SelectionEvent(at, actor, "OVERRIDDEN", chosen, note))

    @property
    def final(self) -> bool:
        return self.state in ("CONFIRMED", "OVERRIDDEN")

    def families_for_extraction(self) -> tuple[str, ...]:
        if not self.final:
            raise SelectionError("the material is not confirmed yet")
        return self.families

    def _check(self, actor: str, at: datetime) -> None:
        if not actor or actor == "system":
            raise SelectionError("a named user must confirm or override")
        if at.tzinfo is None:
            raise SelectionError("timestamps must carry a time zone")
        if self.events and at < self.events[-1].at:
            raise SelectionError("events must be in time order")


def _detect_one(job: tuple[str, str, str]) -> dict[str, Any]:
    from pathlib import Path

    from spec_compliance.v3.reader import read_document
    from spec_compliance.v3.register import load_register

    path, register, doc_id = job
    guess = detect_material(read_document(Path(path)), load_register(register))
    return {"doc_id": doc_id, **guess.as_dict()}


def evaluate(corpus: Any, register: Any, workers: int | None = None) -> dict[str, Any]:
    """Score detection against truth ``families`` on every document of a corpus.

    Groups: single / multi-material x format, with the scan variant (-OCR text layer, -IMG
    image only) as part of the format. ``exact``: proposed set equals truth; ``top1``: the first
    proposal is a truth family; ``none``: nothing proposed (the user must choose); ``wrong``:
    something proposed that is not exact (the user must override).
    """
    import json
    from collections import defaultdict
    from concurrent.futures import ProcessPoolExecutor
    from pathlib import Path

    root = Path(corpus)
    records = [
        json.loads(line)
        for line in (root / "truth/documents.jsonl").read_text("utf-8").splitlines()
    ]
    jobs = [(str(root / r["file"]), str(register), r["doc_id"]) for r in records]
    with ProcessPoolExecutor(workers) as ex:
        guesses = list(ex.map(_detect_one, jobs, chunksize=4))
    groups: dict[str, dict[str, int]] = defaultdict(
        lambda: {"n": 0, "exact": 0, "top1": 0, "none": 0, "wrong": 0}
    )
    misses = []
    for rec, g in zip(records, guesses, strict=True):
        truth = sorted(rec["families"])
        got = sorted(g["proposed"])
        variant = (
            rec["doc_id"].rsplit("-", 1)[1] if rec["doc_id"].endswith(("-OCR", "-IMG")) else ""
        )
        key = f"{'multi' if len(truth) > 1 else 'single'}:{rec['format']}" + (
            f"-{variant}" if variant else ""
        )
        for k in (key, "all"):
            t = groups[k]
            t["n"] += 1
            t["exact"] += got == truth
            t["top1"] += bool(got) and g["proposed"][0] in truth
            t["none"] += not got
            t["wrong"] += bool(got) and got != truth
        if got != truth:
            misses.append(
                {"doc_id": rec["doc_id"], "truth": truth, "proposed": got, "reason": g["reason"]}
            )
    return {
        "detector": DETECTOR_VERSION,
        "evidence_class": "SYNTHETIC",
        "documents": len(records),
        "groups": dict(sorted(groups.items())),
        "misses": misses,
    }
