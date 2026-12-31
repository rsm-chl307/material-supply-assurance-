"""One folder of JSON files on this computer. A file is replaced as a whole, never half written."""

from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import date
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
                kept.append(
                    PromisedDate(
                        po_id=o.po_id,
                        line_no=o.line_no,
                        schedule_no=o.schedule_no,
                        known_on=snapshot.as_of,
                        promised_date=o.due_date,
                        source=PromiseSource.ERP_EXPORT,
                    )
                )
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

    def set_reply_promises(
        self, reply_id: str, lines: set[tuple[str, int]], new: list[PromisedDate]
    ) -> None:
        """What a person accepted from one reply for these order lines. Deciding again replaces
        it, also by nothing. Lines whose decision did not change keep their place in the history,
        otherwise an old date would count as the newest again."""
        with self.lock:
            others = []
            for p in self.promises():
                if p.reply_id != reply_id or (p.po_id, p.line_no) not in lines:
                    others.append(p)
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
