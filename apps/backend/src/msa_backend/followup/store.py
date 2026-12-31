"""One folder of JSON files on this computer. A file is replaced as a whole, never half written."""

from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from followup_contracts import (
    ChaseSettings,
    ErpSnapshot,
    ManualCount,
    OpenPoLine,
    PromisedDate,
    PromiseSource,
    SourceFile,
)

PromiseKey = tuple[str, int, int]


class FollowupStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = threading.RLock()  # hold it over read, change and write
        root.mkdir(parents=True, exist_ok=True)

    def read(self, name: str, default: Any = None) -> Any:
        path = self.root / f"{name}.json"
        return json.loads(path.read_text("utf-8")) if path.exists() else default

    def write(self, name: str, value: Any) -> None:
        path = self.root / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
        os.replace(part, path)

    def names(self, folder: str) -> list[str]:
        return sorted(p.stem for p in (self.root / folder).glob("*.json"))

    def clear(self) -> None:
        with self.lock:
            shutil.rmtree(self.root)
            self.root.mkdir(parents=True)

    # The three exports of a day

    def days(self) -> list[date]:
        return [date.fromisoformat(n) for n in self.names("snapshots")]

    def snapshot(self, day: date) -> ErpSnapshot:
        return ErpSnapshot.model_validate(self.read(f"snapshots/{day}")["snapshot"])

    def files(self, day: date) -> list[SourceFile]:
        return [SourceFile.model_validate(f) for f in self.read(f"snapshots/{day}")["files"]]

    def save_snapshot(self, snapshot: ErpSnapshot, files: list[SourceFile]) -> None:
        """Also adds a date to the history when the ERP itself changed since the export before.

        An ERP that still shows its old values does not undo what a person accepted. As soon as
        somebody changes the order line in the ERP, the ERP counts again.
        """
        with self.lock:
            # Importing a day again replaces what this day added.
            history = self.promises()
            kept = [
                p
                for p in history
                if p.source is not PromiseSource.ERP_EXPORT or p.known_on != snapshot.as_of
            ]
            latest: dict[PromiseKey, PromisedDate] = {}
            split = set()  # the newest entry is one part of a split delivery
            for p in kept:
                if p.known_on > snapshot.as_of:
                    continue
                key = (p.po_id, p.line_no, p.schedule_no)
                last = latest.get(key)
                if last is not None and p.reply_id is not None and last.reply_id == p.reply_id:
                    split.add(key)
                else:
                    split.discard(key)
                latest[key] = p

            # What did the ERP show before? A line can be missing in one export (an unreadable
            # row), so for each line the last day that had it counts.
            before: dict[PromiseKey, OpenPoLine] = {}
            wanted = {(o.po_id, o.line_no, o.schedule_no) for o in snapshot.orders} & latest.keys()
            for day in reversed([d for d in self.days() if d < snapshot.as_of]):
                if wanted <= before.keys():
                    break
                for o in self.snapshot(day).orders:
                    before.setdefault((o.po_id, o.line_no, o.schedule_no), o)

            # What this day already said when it was imported the first time.
            said: dict[PromiseKey, tuple[date, Decimal]] = {}
            if snapshot.as_of in self.days():
                for o in self.snapshot(snapshot.as_of).orders:
                    said[(o.po_id, o.line_no, o.schedule_no)] = (o.due_date, o.ordered_qty)

            for o in snapshot.orders:
                key = (o.po_id, o.line_no, o.schedule_no)
                old = before.get(key)
                same = old is not None and (old.due_date, old.ordered_qty) == (
                    o.due_date,
                    o.ordered_qty,
                )
                if same and key in latest:
                    continue
                # Only the accepted date was typed into the ERP, not the accepted smaller quantity.
                accepted = latest.get(key)
                if (
                    old is not None
                    and accepted is not None
                    and accepted.source is not PromiseSource.ERP_EXPORT
                    and accepted.quantity is not None
                    and key not in split
                    and accepted.promised_date == o.due_date
                    and old.ordered_qty == o.ordered_qty
                ):
                    continue
                entry = PromisedDate(
                    po_id=o.po_id,
                    line_no=o.line_no,
                    schedule_no=o.schedule_no,
                    known_on=snapshot.as_of,
                    promised_date=o.due_date,
                    source=PromiseSource.ERP_EXPORT,
                )
                if said.get(key) == (o.due_date, o.ordered_qty):
                    kept.insert(0, entry)  # not newer than what a person entered since
                else:
                    kept.append(entry)
            self._write_promises(kept)
            body = {
                "snapshot": snapshot.model_dump(mode="json"),
                "files": [f.model_dump(mode="json") for f in files],
            }
            self.write(f"snapshots/{snapshot.as_of}", body)

    # History of promised dates, oldest first

    def promises(self) -> list[PromisedDate]:
        return [PromisedDate.model_validate(p) for p in self.read("promises", [])]

    def add_promises(self, new: list[PromisedDate]) -> None:
        with self.lock:
            self._write_promises([*self.promises(), *new])

    def remove_call(self, call_id: str) -> bool:
        """Take back the dates typed in one call. False: there is no such call."""
        with self.lock:
            history = self.promises()
            kept = [p for p in history if p.reply_id != call_id]
            if len(kept) == len(history):
                return False
            call = next(p for p in history if p.reply_id == call_id)
            key = (call.po_id, call.line_no, call.schedule_no)
            # First, because the export came before what was typed on that day.
            kept = [*self._taken_over(history, key, call_id), *kept]
            self._write_promises(kept)
            return True

    def _taken_over(
        self, history: list[PromisedDate], key: PromiseKey, reply_id: str
    ) -> list[PromisedDate]:
        """The ERP entries that are missing without the entries of this call or reply.

        An export that took over the accepted date got no entry of its own (save_snapshot).
        Without the acceptance it is a change in the ERP, and newer than everything before it."""
        missing: list[PromisedDate] = []
        old: OpenPoLine | None = None
        for day in self.days():
            order: OpenPoLine | None = None
            for o in self.snapshot(day).orders:
                if (o.po_id, o.line_no, o.schedule_no) == key:
                    order = o
            if order is None:
                continue
            newest: PromisedDate | None = None
            for p in history:
                if (p.po_id, p.line_no, p.schedule_no) == key and p.known_on <= day:
                    newest = p
            changed = old is not None and (old.due_date, old.ordered_qty) != (
                order.due_date,
                order.ordered_qty,
            )
            if changed and newest is not None and newest.reply_id == reply_id:
                missing.append(
                    PromisedDate(
                        po_id=order.po_id,
                        line_no=order.line_no,
                        schedule_no=order.schedule_no,
                        known_on=day,
                        promised_date=order.due_date,
                        source=PromiseSource.ERP_EXPORT,
                    )
                )
            old = order
        return missing

    def set_reply_promises(
        self, reply_id: str, lines: set[tuple[str, int]], new: list[PromisedDate]
    ) -> None:
        """What a person accepted from one reply for these order lines. Deciding again replaces
        it, also by nothing. Lines whose decision did not change keep their place in the history,
        otherwise an old date would count as the newest again."""
        with self.lock:
            history = self.promises()
            others = []
            keys = set()
            for p in history:
                if p.reply_id != reply_id or (p.po_id, p.line_no) not in lines:
                    others.append(p)
                else:
                    keys.add((p.po_id, p.line_no, p.schedule_no))
            for key in sorted(keys):
                others = [*self._taken_over(history, key, reply_id), *others]
            self._write_promises([*others, *new])

    def _write_promises(self, promises: list[PromisedDate]) -> None:
        ordered = sorted(promises, key=lambda p: p.known_on)  # stable: same day keeps its order
        self.write("promises", [p.model_dump(mode="json") for p in ordered])

    # Settings and counted stock

    def settings(self) -> ChaseSettings:
        return ChaseSettings.model_validate(self.read("settings", {}))

    def save_settings(self, settings: ChaseSettings) -> None:
        self.write("settings", settings.model_dump(mode="json"))

    def counts(self) -> list[ManualCount]:
        return [ManualCount.model_validate(c) for c in self.read("counts", [])]

    def save_counts(self, counts: list[ManualCount]) -> None:
        self.write("counts", [c.model_dump(mode="json") for c in counts])

    def old_counts(self) -> list[ManualCount]:
        """Counted before the latest export, which says something else; nobody decided yet."""
        return [ManualCount.model_validate(c) for c in self.read("old_counts", [])]

    def save_old_counts(self, counts: list[ManualCount]) -> None:
        self.write("old_counts", [c.model_dump(mode="json") for c in counts])
