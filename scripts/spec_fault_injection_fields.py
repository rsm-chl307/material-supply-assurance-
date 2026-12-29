"""Do the checks of the second design (ADR-058) stop a wrong answer? Free: no model is called.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/spec_fault_injection_fields.py FOLDER REPLIES OUT

Takes the stored replies, breaks every stated answer in one way at a time, and sends the broken
reply through the real checks. Only values that are wrong by the answer key count. Outcomes:
refused, as_text, both (listed beside the value of the rules), warned (an alarm), noted (only light
notes, ADR-059), silent (no warning at all) and counted (used without a person; must be 0). An open
worth is not a warning here, because it does not say that the value may be wrong.
MSA_FAULT_SEED chooses other random faults.
"""

from __future__ import annotations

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

from spec_compliance.assessment.benchmark import approve, judge
from spec_compliance.assessment.requirements import register_spec
from spec_compliance.llm_fallback import ReplyStore
from spec_compliance.llm_fallback.combined import run_combined
from spec_compliance.llm_fallback.fields_checks import is_alarm
from spec_compliance.llm_fallback.unit_choices import choices
from spec_compliance.v3.reader import clean
from spec_compliance.v3.values import ALT, ASKED

SEED = int(os.environ.get("MSA_FAULT_SEED", "137"))
Answer = dict[str, Any]
NUMBER = re.compile(r"(?<![\d.,A-Za-z])\d+(?:[.,]\d+)?(?![\d]|[.,]\d)")


@dataclass(frozen=True, slots=True)
class Broken(ReplyStore):
    reply: str = ""

    def load(self, key: str) -> tuple[str | None, str]:
        return self.reply, ""


@dataclass(frozen=True, slots=True)
class Case:
    a: Answer
    others: list[Answer]
    rows: dict[str, list[str]]
    unit: str
    rng: random.Random


def _first(c: Case, text: str, column: int | None = None) -> Answer:
    values = copy.deepcopy(c.a["values"])
    values[0]["text"] = text
    if column is not None:
        values[0]["column"] = column
    return c.a | {"values": values}


def digit_changed(c: Case) -> Answer | None:
    t = c.a["values"][0]["text"]
    at = [i for i, x in enumerate(t) if x.isdigit()]
    if not at:
        return None
    i = c.rng.choice(at)
    return _first(c, t[:i] + c.rng.choice([d for d in "123456789" if d != t[i]]) + t[i + 1 :])


def number_cut(c: Case) -> Answer | None:
    """ "3.5" of "93.5"."""
    t = c.a["values"][0]["text"]
    return _first(c, t[1:]) if re.match(r"\d\d", t) else None


def limit_turned(c: Case) -> Answer | None:
    turned = {"MIN": "MAX", "MAX": "MIN"}.get(c.a["kind"])
    return c.a | {"kind": turned} if turned else None


def limit_dropped(c: Case) -> Answer | None:
    if c.a["kind"] not in ("MIN", "MAX", "RANGE"):
        return None
    return c.a | {"kind": "SINGLE", "limit_text": None, "values": c.a["values"][:1]}


def limit_invented(c: Case) -> Answer | None:
    if c.a["kind"] != "SINGLE":
        return None
    return c.a | {"kind": c.rng.choice(("MIN", "MAX")), "limit_text": c.a["name_text"]}


def unit_changed(c: Case) -> Answer | None:
    """Another unit that could be converted, but is not the one in the document."""
    known = sorted({**ALT.get(c.unit, {}), **ASKED.get(c.unit, {})} | {c.unit: 1})
    rest = [u for u in known if u != c.a["unit_text"]]
    return c.a | {"unit_text": c.rng.choice(rest)} if rest and c.a["unit_text"] else None


def choice_changed(c: Case) -> Answer | None:
    """Another entry of the list of units, with the words of the document unchanged (ADR-067)."""
    rest = [u for u in choices(c.unit) if u != c.a["unit_code"]]
    return c.a | {"unit_code": c.rng.choice(rest)} if rest and c.a["unit_text"] else None


def other_column(c: Case) -> Answer | None:
    """A number of another cell in the same row, with everything else unchanged."""
    if len(c.a["values"]) != 1:
        return None
    mine = c.a["values"][0]
    found = [
        (m[0], i)
        for i, x in enumerate(c.rows.get(c.a["row_id"], []), 1)
        if i != mine["column"] and len(x) < 60
        for m in NUMBER.finditer(x)
        if m[0] != mine["text"]
    ]
    return _first(c, *c.rng.choice(found)) if found else None


def other_row(c: Case) -> Answer | None:
    """The hardest one: a number in the same column of a neighbouring row, all words as before."""
    if len(c.a["values"]) != 1:
        return None
    ids, col = list(c.rows), c.a["values"][0]["column"]
    at = ids.index(c.a["row_id"])
    found = [
        (r, m[0])
        for r in ids[max(0, at - 3) : at + 4]
        if r != c.a["row_id"] and len(c.rows[r]) >= col and len(c.rows[r][col - 1]) < 60
        for m in NUMBER.finditer(c.rows[r][col - 1])
    ]
    if not found:
        return None
    row, number = c.rng.choice(found)
    return _first(c, number) | {"row_id": row}


def other_item(c: Case) -> Answer | None:
    """The complete and consistent answer of another item."""
    return c.rng.choice(c.others) | {"item_id": c.a["item_id"]} if c.others else None


FAULTS: dict[str, Callable[[Case], Answer | None]] = {
    f.__name__: f
    for f in (
        digit_changed,
        number_cut,
        limit_turned,
        limit_dropped,
        limit_invented,
        unit_changed,
        choice_changed,
        other_column,
        other_row,
        other_item,
    )
}


def break_document(task: tuple[str, dict[str, Any], Path]) -> list[dict[str, Any]]:
    folder, doc, replies = task
    d = llm.prepare((folder, public.record(doc)))
    gw = llm.gateway(None)
    real = run_combined(gw, d["job"], labels.REGISTER, llm.CONFIG, ReplyStore(replies))
    if real.audit.source != "STORE":
        return []
    fields = ("item_id", "answer", "kind", "row_id", "values", "name_text", "limit_text",
              "unit_text", "unit_code", "worth", "worth_text", "condition_text")  # fmt: skip
    given = {i.ctq_id: {k: i.answer[k] for k in fields} for i in real.audit.items if i.answer}
    found = [a for a in given.values() if a["answer"] == "STATED" and a["values"]]
    found = [a for a in found if a["kind"] != "CATEGORY"]
    rows = {f"R{r.index}": [clean(x) for x in r.cells] for r in d["job"].doc.rows}
    facts = {f["ctq_id"]: f for f in d["rec"]["facts"]}
    spec = approve(
        register_spec(labels.REGISTER, doc["material"], doc["variant"], datetime.now(UTC))
    )
    kinds = {r.parameter: r.value_kind.value for r in spec}
    units = {r.parameter: r.unit.value if r.unit else "" for r in spec}
    out = []
    for name, fault in FAULTS.items():
        for a in found:
            item = a["item_id"]
            rng = random.Random(f"{SEED}/{doc['doc_id']}/{item}/{name}")
            others = [o for o in found if o["item_id"] != item]
            new = fault(Case(copy.deepcopy(a), others, rows, units.get(item, ""), rng))
            if new is None:
                continue
            reply = json.dumps({"items": [new if i == item else x for i, x in given.items()]})
            store = Broken(replies, reply)
            res = run_combined(gw, d["job"], labels.REGISTER, llm.CONFIG, store)
            assert not res.audit.problem, res.audit.problem
            said = next(i for i in res.audit.items if i.ctq_id == item)
            shown, fact = res.suggestions.get(item), facts[item]
            used = next(e for e in res.extractions if e.ctq_id == item)
            if shown is not None and labels.same_value(fact, shown.value):
                fate = "still_right"
            elif used.status == "STATED" and used.value is not None:
                fate = "still_right" if labels.same_value(fact, used.value) else "counted"
            elif said.result == "TWO_VALUES":
                fate = "both"
            elif shown is None:
                fate = "as_text" if said.result == "AS_WRITTEN" else "refused"
            else:
                fate = (
                    "warned" if is_alarm(said.warnings) else "noted" if said.warnings else "silent"
                )
            false_pass = False
            if fate in ("warned", "noted", "silent"):
                offered = [
                    public.as_specification(res.suggestions.get(e.ctq_id), kinds) or e
                    for e in res.extractions
                ]
                judged = judge(d["rec"], str(labels.REGISTER), offered)["rows"]
                row = next(r for r in judged if r["ctq_id"] == item)
                false_pass = row["got"] == "PASS" != row["want"]
            out.append(
                {
                    "doc": doc["doc_id"],
                    "item": item,
                    "fault": name,
                    "fate": fate,
                    "check": said.failed_check,
                    "warnings": [w[0] for w in said.warnings],
                    "false_pass": false_pass,
                    "broken": new,
                }
            )
    return out


def main() -> int:
    folder, replies, target = map(Path, sys.argv[1:4])
    docs, _ = labels.load(folder)
    with ProcessPoolExecutor(10) as pool:
        rows = [
            r
            for x in pool.map(break_document, [(str(folder), d, replies) for d in docs])
            for r in x
        ]
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for r in rows:
        for key in (r["fault"], "all"):
            table[key][r["fate"]] += 1
            table[key]["wrong"] += r["fate"] != "still_right"
            table[key]["false_pass_if_unread"] += r["false_pass"]
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    for name, c in table.items():
        print(f"{name:16}", dict(c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
