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
        """Also adds dates to the history that the ERP shows and the history does not know yet."""
        with self.lock:
            history = self.promises()
            latest: dict[PromiseKey, PromisedDate] = {}
            latest_erp: dict[PromiseKey, PromisedDate] = {}
            for p in history:
                # The same day imported again is judged against the days before it.
                if p.source is PromiseSource.ERP_EXPORT and p.known_on >= snapshot.as_of:
                    continue
                latest[p.po_id, p.line_no, p.schedule_no] = p
                if p.source is PromiseSource.ERP_EXPORT:
                    latest_erp[p.po_id, p.line_no, p.schedule_no] = p
            kept = [
                p
                for p in history
                if p.source is not PromiseSource.ERP_EXPORT or p.known_on != snapshot.as_of
            ]
            for o in snapshot.orders:
                key = (o.po_id, o.line_no, o.schedule_no)
                if key in latest and latest[key].promised_date == o.due_date:
                    continue
                # The ERP still shows its old date after a person accepted a new one.
                if key in latest_erp and latest_erp[key].promised_date == o.due_date:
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
