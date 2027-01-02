"""Score the reading of supplier messages: rules (A), model (B), model with the rules as second
opinion (C). Plan and pass rule: docs/planning/REPLY_READING_AI_PLAN.md.

Run in apps/backend:
  uv run python ../../scripts/score_reply_reading.py SET.json OUT [--ask] [--again N]
--ask sends the messages that have no stored form yet (paid). Without it only stored forms are used.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from followup_contracts import OpenPoLine, Part
from order_followup.replies import compare_message, read_message
from order_followup.replies.ai_read import (
    INSTRUCTIONS,
    cut,
    data_for,
    form_for,
    read_filled_form,
    with_second_opinion,
)

from msa_backend.followup.assistant_ai import LONG_FORM_TOKENS, from_environment

parser = argparse.ArgumentParser()
parser.add_argument("set", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--ask", action="store_true")
parser.add_argument("--again", type=int, default=0, help="ask the first N a second time")
parser.add_argument("--details", action="store_true", help="only for known messages")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
messages = json.loads(args.set.read_text("utf-8"))


def orders_of(m: dict[str, Any]) -> tuple[list[OpenPoLine], tuple[Part, ...]]:
    own, parts = [], {}
    for o in m["orders"]:
        own.append(
            OpenPoLine(
                po_id=o["po_id"],
                line_no=o["line_no"],
                material_id=o["material_id"],
                supplier_id=m["supplier_id"],
                supplier_name=m["supplier_name"],
                ordered_qty=Decimal(o["quantity"]),
                unit=o["unit"],
                due_date=date.fromisoformat(o["due_date"]),
                unit_price=Decimal(o["unit_price"]),
                price_per=Decimal(o.get("price_per") or "1"),
                currency=o["currency"],
            )
        )
        parts[o["material_id"]] = Part(
            material_id=o["material_id"], name=o["material_name"], unit=o["unit"]
        )
    return own, tuple(parts.values())


def rules_of(m: dict[str, Any]) -> Any:
    own, parts = orders_of(m)
    received = date.fromisoformat(m["received_on"])
    attachments = tuple(m["attachments"])
    return read_message(m["subject"], m["body"], attachments, received, own, tuple(own), parts)


def ask(m: dict[str, Any], folder: Path) -> float | None:
    """Store the filled form of one message. None: it was there already."""
    path = folder / f"{m['id']}.json"
    if path.exists():
        return None
    own, parts = orders_of(m)
    pieces = cut(m["subject"], m["body"], rules_of(m).old_text)
    names = {p.material_id: p.name for p in parts}
    data = data_for(pieces, own, names, date.fromisoformat(m["received_on"]))
    started = time.monotonic()
    filled = ai.fill_form("reply", INSTRUCTIONS, data, form_for(own), LONG_FORM_TOKENS)
    seconds = round(time.monotonic() - started, 1)
    path.write_text(json.dumps({"form": filled, "seconds": seconds}, ensure_ascii=False), "utf-8")
    return seconds


first, second = args.out / "first", args.out / "second"
if args.ask:
    first.mkdir(exist_ok=True)
    second.mkdir(exist_ok=True)
    ai = from_environment(os.environ, args.out.parent / "reply-ledger")  # one for all steps
    if ai is None or not ai.available():
        raise SystemExit("no model: MSA_FOLLOWUP_AI, the key or the kill switch")
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda m: ask(m, first), messages))
        list(pool.map(lambda m: ask(m, second), messages[: args.again]))


def values_of(line: Any) -> dict[str, str]:
    return {
        d.field.value: d.replied
        for d in line.differences
        if not d.from_later and d.field.value != "CURRENCY"
    }


def plain(number: str | Decimal) -> str:
    return format(Decimal(number).normalize(), "f")


def wanted_values(expected: dict[str, Any], order: dict[str, Any]) -> dict[str, str]:
    """What the comparison should show for a clear answer; empty: the same as the order."""
    wanted: dict[str, str] = {}
    deliveries = expected.get("deliveries") or []
    total = plain(order["quantity"])
    if len(deliveries) == 1:
        d = deliveries[0]
        if d.get("date") and d["date"] != order["due_date"]:
            wanted["DATE"] = d["date"]
        if d.get("quantity") and plain(d["quantity"]) != total:
            wanted["QUANTITY"] = plain(d["quantity"])
    elif deliveries:
        ordered = sorted(deliveries, key=lambda d: d["date"])
        if all(d.get("quantity") for d in ordered):
            wanted["SPLIT"] = "; ".join(f"{d['date']} {plain(d['quantity'])}" for d in ordered)
            in_all = plain(sum((Decimal(d["quantity"]) for d in ordered), Decimal(0)))
            if in_all != total:
                wanted["QUANTITY"] = in_all
    if expected.get("price") and plain(expected["price"]) != plain(order["unit_price"]):
        wanted["PRICE"] = plain(expected["price"])
    return wanted


def judge(m: dict[str, Any], comparison: Any) -> tuple[dict[str, str], list[str]]:
    """One verdict for each order line, and the faults of the whole message."""
    shown = [s.quote for s in comparison.other_sentences] + [x.quote for x in comparison.warnings]
    shown += [r.quote for r in comparison.not_assigned] + list(comparison.missing_attachments)
    in_lines: list[str] = []
    for line in comparison.lines:
        in_lines += [*line.unclear, *(d.quote for d in line.differences)]
    orders = {f"{o['po_id']}/{o['line_no']}": o for o in m["orders"]}
    verdicts: dict[str, str] = {}
    for line in comparison.lines:
        key = f"{line.po_id}/{line.line_no}"
        expected = m["expect"][key]
        want, got = expected["status"], line.status.value
        if want == "EXCLUDED":
            continue
        later_only = got == "CHANGED" and not values_of(line)  # noted for later orders: decided
        values = wanted_values(expected, orders[key]) if want == "NEW" else {}
        ships = any(d.get("basis") == "SHIPMENT" for d in expected.get("deliveries") or [])
        if want == "NEW" and not values and not ships:
            want = "SAME"
        if want in ("SAME", "NOT_MENTIONED"):
            if got == want:
                verdict = "right"
            elif got in ("UNCLEAR", "NOT_MENTIONED") or later_only:
                verdict = "false alarm"
            else:
                verdict = "WRONG"
        elif want == "NEW":
            if got == "CHANGED" and ships:
                verdict = "WRONG" if "DATE" in values_of(line) else "right"
            elif got == "CHANGED":
                verdict = "right" if values_of(line) == values else "WRONG"
            elif got == "UNCLEAR":
                verdict = "to a person" if not ships else "right to a person"
            else:
                verdict = "shown elsewhere" if shown else "SILENT"
                if got == "SAME":
                    verdict = "WRONG"
        else:
            if got == "UNCLEAR" or later_only:
                verdict = "right to a person"
            elif got == "NOT_MENTIONED":
                verdict = "shown elsewhere" if shown else "SILENT"
            else:
                verdict = "AS AGREEMENT"
        verdicts[key] = verdict

    faults = []
    visible = [q for q in shown + in_lines if q]
    squeeze = lambda text: "".join(text.split())  # noqa: E731
    for text in m.get("must_show", []):
        if not any(squeeze(text) in squeeze(q) or squeeze(q) in squeeze(text) for q in visible):
            faults.append("SENTENCE NOT SHOWN")
    codes = {x.code for x in comparison.warnings}
    for warning in m.get("warnings", []):
        code = {"BANK_ACCOUNT": "BANK_ACCOUNT_CHANGED", "INSTRUCTION": "INSTRUCTION_IN_MESSAGE"}
        if code[warning] not in codes:
            faults.append(f"NO WARNING {warning}")
    return verdicts, faults


def read_all(variant: str, folder: Path, chosen: list[dict[str, Any]]) -> dict[str, Any]:
    results = {}
    for m in chosen:
        own, _ = orders_of(m)
        rules = rules_of(m)
        by_rules, _ = compare_message(m["id"], m["supplier_id"], own, rules)
        comparison = by_rules
        if variant != "A":
            filled = json.loads((folder / f"{m['id']}.json").read_text("utf-8"))["form"]
            if filled is not None:
                pieces = cut(m["subject"], m["body"], rules.old_text)
                received = date.fromisoformat(m["received_on"])
                reading = read_filled_form(filled, pieces, own, received, rules)
                comparison, _ = compare_message(m["id"], m["supplier_id"], own, reading)
                if variant == "C":
                    comparison = with_second_opinion(comparison, by_rules)
        results[m["id"]] = (m, comparison, *judge(m, comparison))
    return results


def report(variant: str, results: dict[str, Any]) -> None:
    print(f"== {variant}")
    for group in ("ordinary", "difficult"):
        of = [r for r in results.values() if r[0]["group"] == group]
        lines = Counter(v for r in of for v in r[2].values())
        total = sum(lines.values())
        faults = Counter(f for r in of for f in r[3])
        print(f"{group}: {len(of)} messages, {total} lines", dict(lines), dict(faults))
        if group == "ordinary" and of:
            done = 0
            for _, comparison, verdicts, bad in of:
                open_line = any(x.status.value == "UNCLEAR" for x in comparison.lines)
                fine = all(v == "right" for v in verdicts.values())
                done += not open_line and fine and not bad and not comparison.not_assigned
            alarms = lines["false alarm"]
            print(f"   finished {done}/{len(of)} = {done / len(of):.0%}")
            print(f"   false alarms {alarms}/{total} = {alarms / total:.0%}")
    if args.details:
        for m, comparison, verdicts, bad in results.values():
            odd = {k: v for k, v in verdicts.items() if not v.startswith("right")}
            if odd or bad:
                got = {
                    f"{x.po_id}/{x.line_no}": (x.status.value, values_of(x))
                    for x in comparison.lines
                    if f"{x.po_id}/{x.line_no}" in odd
                }
                print(m["id"], odd, bad, got, repr(m["body"][:220]))


stored = first.is_dir() and all((first / f"{m['id']}.json").exists() for m in messages)
for variant in ("A", "B", "C") if stored else ("A",):
    report(variant, read_all(variant, first, messages))
if stored:
    forms = [json.loads((first / f"{m['id']}.json").read_text("utf-8")) for m in messages]
    seconds = sorted(f["seconds"] for f in forms)
    print(
        "no answer:",
        sum(f["form"] is None for f in forms),
        "seconds: median",
        seconds[len(seconds) // 2],
        "95 %",
        seconds[int(len(seconds) * 0.95)],
    )
if args.again and second.is_dir():
    chosen = messages[: args.again]
    for variant in ("B", "C"):
        one, two = read_all(variant, first, chosen), read_all(variant, second, chosen)
        same = 0
        for key in one:
            a = [(x.status, values_of(x)) for x in one[key][1].lines]
            b = [(x.status, values_of(x)) for x in two[key][1].lines]
            same += a == b
        print(f"{variant} asked twice: the same {same}/{len(chosen)}")
        report(f"{variant}, second answers", two)
