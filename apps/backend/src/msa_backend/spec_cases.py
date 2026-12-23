"""Local file store for uploaded SPEC documents and their review events (MVP steps 7-8).

One directory per document: the unchanged upload and ``events.jsonl``. Events are only ever
appended. Each line carries the SHA-256 of the previous line, so an edited, removed or
reordered line is detected on reading. The chain does not protect against someone who rewrites
the whole file; that needs the database audit trail (ADR-026), which this local version does
not use.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_PAGES = 200
SUFFIXES = (".pdf", ".docx", ".xlsx", ".csv")
_CASE_ID = re.compile(r"^[0-9a-f]{32}$")
_ZIP_MEMBER = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}
_START = "0" * 64


class StoreError(ValueError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def check_upload(filename: str, content: bytes) -> str:
    """Return the accepted suffix; the content must match it."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUFFIXES:
        raise StoreError(415, "unsupported_type", "Upload a PDF, DOCX, XLSX or CSV file")
    if not content:
        raise StoreError(422, "empty_file", "The file is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise StoreError(413, "file_too_large", "The file is larger than 20 MB")
    ok = True
    if suffix == ".pdf":
        ok = b"%PDF-" in content[:1024]
    elif suffix == ".csv":
        ok = b"\x00" not in content
    else:
        ok = content.startswith(b"PK\x03\x04")
    if not ok:
        raise StoreError(415, "content_mismatch", "The content does not match the file type")
    return suffix


def check_archive(path: Path) -> None:
    """Refuse archives that unpack to an unreasonable size or are not the claimed format."""
    member = _ZIP_MEMBER.get(path.suffix)
    if member is None:
        return
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES or len(infos) > 5000:
                raise StoreError(413, "file_too_large", "The file unpacks to too much data")
            if member not in z.namelist():
                raise StoreError(415, "content_mismatch", "The content does not match the type")
    except zipfile.BadZipFile as exc:
        raise StoreError(415, "content_mismatch", "The file is damaged") from exc


def _line(event: dict[str, Any]) -> str:
    return json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class CaseStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    # ------------------------------------------------------------------ read
    def _dir(self, case_id: str) -> Path:
        path = self.root / case_id
        if not _CASE_ID.fullmatch(case_id) or not (path / "events.jsonl").is_file():
            raise StoreError(404, "case_not_found", "No such document")
        return path

    def events(self, case_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        prev = _START
        text = (self._dir(case_id) / "events.jsonl").read_text("utf-8")
        for n, line in enumerate(text.splitlines(), start=1):
            try:
                event = json.loads(line)
                valid = event["prev"] == prev and event["seq"] == n
            except (ValueError, KeyError, TypeError):
                valid = False
            if not valid:
                raise StoreError(500, "history_damaged", "The review history failed verification")
            prev = hashlib.sha256(line.encode()).hexdigest()
            out.append(event)
        if not out:
            raise StoreError(500, "history_damaged", "The review history is empty")
        return out

    def source(self, case_id: str, events: list[dict[str, Any]]) -> Path:
        data = events[0]["data"]
        path = self._dir(case_id) / f"source{data['suffix']}"
        if hashlib.sha256(path.read_bytes()).hexdigest() != data["sha256"]:
            raise StoreError(500, "history_damaged", "The stored file has changed")
        return path

    def case_ids(self) -> list[str]:
        if not self.root.is_dir():
            return []
        found = [p for p in self.root.iterdir() if (p / "events.jsonl").is_file()]
        found.sort(key=lambda p: (p / f"source{_suffix(p)}").stat().st_mtime, reverse=True)
        return [p.name for p in found if _CASE_ID.fullmatch(p.name)]

    def folder(self, case_id: str) -> Path:
        """For files that belong to the document and are deleted with it."""
        return self._dir(case_id)

    def page_image(self, case_id: str, number: int) -> Path:
        folder = self._dir(case_id) / "pages"
        folder.mkdir(mode=0o700, exist_ok=True)
        return folder / f"{number}.png"

    # ------------------------------------------------------------------ write
    def stage(self, suffix: str, content: bytes) -> tuple[str, Path]:
        """Write the upload first; it becomes a case only with its first event."""
        case_id = uuid.uuid4().hex
        folder = self.root / case_id
        folder.mkdir(mode=0o700, parents=True)
        path = folder / f"source{suffix}"
        path.write_bytes(content)
        path.chmod(0o600)
        return case_id, path

    def discard(self, case_id: str) -> None:
        """Remove a staged upload that never became a case."""
        folder = self.root / case_id
        if _CASE_ID.fullmatch(case_id) and not (folder / "events.jsonl").exists():
            for p in folder.glob("source.*"):
                p.unlink()
            folder.rmdir()

    def create(self, case_id: str, actor: str, data: dict[str, Any]) -> None:
        path = self.root / case_id / "events.jsonl"
        event = self._event([], "UPLOADED", actor, data, _START)
        with path.open("x", encoding="utf-8") as fh:
            fh.write(_line(event) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    @contextmanager
    def locked(self, case_id: str) -> Iterator[None]:
        """Exclusive access from reading the state to appending the event."""
        with (self._dir(case_id) / "lock").open("w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    def append(
        self,
        case_id: str,
        events: list[dict[str, Any]],
        kind: str,
        actor: str,
        data: dict[str, Any],
        at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Append one event; call inside ``locked`` with the events read there."""
        prev = hashlib.sha256(_line(events[-1]).encode()).hexdigest()
        event = self._event(events, kind, actor, data, prev, at)
        with (self._dir(case_id) / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(_line(event) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return [*events, event]

    @staticmethod
    def _event(
        events: list[dict[str, Any]],
        kind: str,
        actor: str,
        data: dict[str, Any],
        prev: str,
        at: datetime | None = None,
    ) -> dict[str, Any]:
        return {
            "seq": len(events) + 1,
            "at": (at or datetime.now(UTC)).isoformat(),
            "actor": actor,
            "identity": "SELF_DECLARED",  # no authentication yet (MVP step 10)
            "type": kind,
            "data": data,
            "prev": prev,
        }


def _suffix(folder: Path) -> str:
    return next((p.suffix for p in folder.glob("source.*")), "")
