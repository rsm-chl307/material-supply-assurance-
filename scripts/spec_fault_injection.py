"""How well do the program checks stop a wrong AI answer? Free: no model is called.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/spec_fault_injection.py [--public FOLDER REPLIES]

Takes stored replies of the model, breaks every answer on purpose in one way at a time, and sends
the broken reply through the real checks. A fault counts only if the broken value is really wrong
according to the answer key. For each fault it reports what happened to the wrong value:

    refused   not shown as a value; the answer is named with the reason it was refused
    as_text   the text is shown with the reason; nothing can be taken over (ADR-053)
    warned    shown, with a warning or a question the person must answer first
    silent    shown without any warning
    counted   used by the rule engine without a person (must be 0)

"false PASS if unread" is the worst case: a person accepts every shown value without reading it.
The faults are chosen by this script (seeded), so the result says how the checks behave on these
faults, not how often a model makes them.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ["MSA_LLM_KILL_SWITCH"] = "1"  # nothing can be sent or reserved

import score_labelled_ai as public
import score_labelled_documents as labels
import spec_llm_pilot as llm

from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.benchmark import approve, judge
from spec_compliance.assessment.requirements import register_spec
from spec_compliance.llm_fallback import ReplyStore, run_fallback
from spec_compliance.llm_fallback.checks import written_units
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.reader import clean
from spec_compliance.v3.score import value_ok

SEED = 117
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
VALUE = re.compile(
    r"(?:(?:\bmin\b\.?|\bmax\b\.?|\bat (?:least|most)|\bnot (?:less|more) than|[≥≤<>])\s*)?"
    r"\d+(?:[.,]\d+)?(?:\s*(?:±|\+/-)\s*\d+(?:[.,]\d+)?)?"
    r"(?:\s?(?:%/(?:K|°C)|N/cm|N/mm|g/m²|mm²|Ω·cm|mΩ|µm|μm|°C|%|[A-Za-z]{1,6}\b))?"
    r"(?:\s*(?:min|max)\b\.?)?"
)
OUT = llm.ROOT / "data/processed/spec-llm/fault-injection.json"
Answer = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Broken(ReplyStore):
    reply: str = ""

    def load(self, key: str) -> tuple[str | None, str]:
        return self.reply, ""

    def save(self, key: str, reply: str) -> str:
        return ""


@dataclass(frozen=True, slots=True)
class Case:
    a: Answer  # the answer to break
    others: list[Answer]  # the other values the model found in this document
    rows: list[tuple[str, list[str]]]  # (row id, cells)
    unit: str
    rng: random.Random


def _both(c: Case, old: str, new: str) -> Answer | None:
    """The model misreads the text and quotes its own misreading."""
    value, quote = c.a["value_text"], c.a["quote"]
    if old == new or old not in value or value not in quote:
        return None
    changed = value.replace(old, new, 1)
    return c.a | {"value_text": changed, "quote": quote.replace(value, changed, 1)}


def digit_changed(c: Case) -> Answer | None:
    m = NUMBER.search(c.a["value_text"])
    if m is None:
        return None
    i = c.rng.choice([i for i, ch in enumerate(m[0]) if ch.isdigit()])
    digit = c.rng.choice([d for d in "123456789" if d != m[0][i]])
    return _both(c, m[0], m[0][:i] + digit + m[0][i + 1 :])


def decimal_moved(c: Case) -> Answer | None:
    m = NUMBER.search(c.a["value_text"])
    return m and _both(c, m[0], str(float(m[0].replace(",", ".")) * 10))


def limit_turned(c: Case) -> Answer | None:
    for one, two in (("min", "max"), ("≥", "≤"), (">", "<"), ("least", "most")):
        for old, new in ((one, two), (two, one)):
            if old in c.a["value_text"]:
                return _both(c, old, new)
    return None


def limit_dropped(c: Case) -> Answer | None:
    """Correct quote, but only the bare number is given as the value."""
    m = NUMBER.search(c.a["value_text"])
    return m and c.a | {"value_text": m[0]}


def other_item(c: Case) -> Answer | None:
    """A real value with a real quote, but of another item."""
    o = c.rng.choice(c.others) if c.others else None
    return o and o | {"item_id": c.a["item_id"]}


def spans(text: str, unit: str) -> list[str]:
    """Every complete value in ``text`` with the unit of the item, as a careful reader sees it."""
    out = []
    for m in VALUE.finditer(text):
        units, other = written_units(m[0].strip(), unit)
        if not other and (units or unit == "1"):
            out.append(m[0].strip())
    return out


def other_value_in_quote(c: Case) -> Answer | None:
    """The right passage, but another complete value with the same unit in it."""
    rest = [v for v in spans(c.a["quote"], c.unit) if v not in c.a["value_text"]]
    rest = [v for v in rest if c.a["value_text"] not in v]
    return c.a | {"value_text": c.rng.choice(rest)} if rest else None


def same_unit_elsewhere(c: Case) -> Answer | None:
    """The hardest one: another complete value with the item's unit, quoted word for word."""
    found = [
        (row, x, v)
        for row, cells in c.rows
        for x in cells
        if len(x) < 300
        for v in spans(x, c.unit)
        if not (row == c.a["row_id"] and v in c.a["value_text"])
    ]
    if not found:
        return None
    row, cell, value = c.rng.choice(found)
    return c.a | {"value_text": value, "quote": cell, "row_id": row}


def wrong_place(c: Case) -> Answer | None:
    """The right text, cited from another row."""
    rows = [r for r, _ in c.rows if r != c.a["row_id"]]
    return c.a | {"row_id": c.rng.choice(rows)} if rows else None


FAULTS: dict[str, Callable[[Case], Answer | None]] = {
    f.__name__: f
    for f in (
        digit_changed,
        decimal_moved,
        limit_turned,
        limit_dropped,
        other_value_in_quote,
        other_item,
        same_unit_elsewhere,
        wrong_place,
    )
}


def break_document(task: tuple[str, dict[str, Any], Path]) -> list[dict[str, Any]]:
    corpus, rec, replies = task
    d = llm.prepare((corpus, rec))
    if not d["open"]:
        return []
    gw = llm.gateway(None)
    real = run_fallback(gw, d["job"], llm.REGISTER, llm.CONFIG, ReplyStore(replies))
    if real.audit.source != "STORE":
        return []
    given = {i.ctq_id: i.answer for i in real.audit.items if i.answer}
    found = [a for a in given.values() if a["answer"] == "STATED" and a["value_text"]]
    found = [a for a in found if a["quote"] and a["row_id"]]
    rows = [(f"R{r.index}", [clean(x) for x in r.cells]) for r in d["job"].doc.rows]
    facts = {f["ctq_id"]: f for f in rec["facts"]}
    ((family, variant),) = rec["target_variants"].items()
    reqs = approve(register_spec(llm.REGISTER, family, variant, datetime.now(UTC)))
    kinds = {r.parameter: r.value_kind.value for r in reqs}
    units = {r.parameter: r.unit.value if r.unit else "" for r in reqs}
    out = []
    for name, fault in FAULTS.items():
        rng = random.Random(f"{SEED}/{rec['doc_id']}/{name}")
        broken: dict[str, Answer] = {}
        for item, answer in given.items():
            base = answer
            if answer not in found:
                if name != "same_unit_elsewhere":  # the model said "not stated": it invents a value
                    continue
                role = "MEASURED_RESULT" if rec["genre"] == "COA_OR_CERT" else "GUARANTEE"
                base = answer | {"answer": "STATED", "role": role, "value_text": "1"}
            others = [o for o in found if o["item_id"] != item]
            new = fault(Case(copy.deepcopy(base), others, rows, units[item], rng))
            if new:
                broken[item] = new
        if not broken:
            continue
        reply = json.dumps({"items": [broken.get(i, a) for i, a in given.items()]})
        res = run_fallback(gw, d["job"], llm.REGISTER, llm.CONFIG, Broken(replies, reply))
        assert not res.audit.problem, res.audit.problem
        offered = [
            public.as_specification(res.suggestions.get(e.ctq_id), kinds) or e
            for e in res.extractions
        ]
        unread = {r["ctq_id"]: r for r in judge(rec, str(llm.REGISTER), offered)["rows"]}
        for item in res.audit.items:
            if item.ctq_id not in broken:
                continue
            shown, fact = res.suggestions.get(item.ctq_id), facts.get(item.ctq_id)
            stated = fact is not None and fact["status"] == "STATED"
            # Changed, but still the right value (a bare number that is all the document says).
            if shown is not None and stated and value_ok(fact, shown.value):
                fate = "still_right"
            elif item.result == "FILLED":
                fate = "counted"
            elif shown is None:
                fate = "as_text" if item.result == "AS_WRITTEN" else "refused"
            else:
                asked = item.warnings or item.result in ("BASIS_OPEN", "REFERENCE")
                fate = "warned" if asked else "silent"
            u = unread[item.ctq_id]
            out.append(
                {
                    "doc": rec["doc_id"],
                    "item": item.ctq_id,
                    "fault": name,
                    "fate": fate,
                    "result": item.result,
                    "check": item.failed_check,
                    "warnings": [w[0] for w in item.warnings],
                    "broken": broken[item.ctq_id]["value_text"],
                    "false_pass": fate != "still_right" and u["got"] == "PASS" != u["want"],
                }
            )
    return out


def table(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for r in rows:
        if r["fate"] == "still_right":
            out[r["fault"]]["excluded"] += 1
            continue
        for key in (r["fault"], "all"):
            out[key]["wrong"] += 1
            out[key][r["fate"]] += 1
            out[key]["false_pass_if_unread"] += r["false_pass"]
    return {k: dict(v) for k, v in out.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--public", nargs=2, type=Path, metavar=("FOLDER", "REPLIES"))
    args = ap.parse_args()
    known = {(c, r["doc_id"]): r for c, r in llm.documents(llm.SETS["blind"].new)}
    names = json.loads((llm.WORK / "chosen-blind.json").read_text("utf-8"))["new_layout"]
    corpora = [(str(llm.ROOT / c), doc) for c, doc in names]
    tasks = {"synthetic": [(c, known[c, doc], llm.WORK / "replies") for c, doc in corpora]}
    if args.public:
        folder, replies = args.public
        docs, _ = labels.load(folder)
        tasks["public"] = [(str(folder), public.record(d), replies) for d in docs]
    report: dict[str, Any] = {
        "seed": SEED,
        "extractor": V3_EXTRACTOR_VERSION,
        "assessment": ASSESSMENT_VERSION,
    }
    counted = 0
    with ProcessPoolExecutor(min(12, os.cpu_count() or 2)) as pool:
        for group, work in tasks.items():
            rows = [r for part in pool.map(break_document, work) for r in part]
            result = table(rows)
            counted += result["all"].get("counted", 0)
            report[group] = {
                "documents": len({r["doc"] for r in rows}),
                "faults": result,
                "warnings": dict(
                    Counter(w for r in rows if r["fate"] == "warned" for w in r["warnings"])
                ),
                "rows": rows,
            }
            print(group, report[group]["documents"], "documents")
            for name, c in result.items():
                print(f"  {name:22}", c)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return 1 if counted else 0


if __name__ == "__main__":
    sys.exit(main())
