"""Paid replies kept on disk, so that a change of the rules or checks costs nothing.

One JSON file per request key. An entry quotes the document it belongs to: keep the directory
out of Git (for example under ``data/processed/``).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


@dataclass(frozen=True, slots=True)
class ReplyStore:
    directory: Path

    def path(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def load(self, key: str) -> tuple[str | None, str]:
        """(reply, "") on a hit, (None, "") on a miss, (None, problem) for a bad entry."""
        try:
            raw = self.path(key).read_text("utf-8")
        except FileNotFoundError:
            return None, ""
        except (OSError, UnicodeDecodeError) as err:
            return None, f"STORE_ENTRY_CORRUPT: {type(err).__name__}"
        try:
            entry = json.loads(raw)
            reply = entry["reply"]
            ok = entry["key"] == key and entry["reply_sha256"] == sha256(reply)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            ok = False
        return (reply, "") if ok else (None, "STORE_ENTRY_CORRUPT: content")

    def save(self, key: str, reply: str) -> str:
        """Write the entry atomically; returns a problem text instead of raising."""
        entry = {"key": key, "reply": reply, "reply_sha256": sha256(reply)}
        tmp = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=".tmp-")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(entry, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path(key))
        except OSError as err:
            if tmp is not None:
                Path(tmp).unlink(missing_ok=True)
            return f"STORE_WRITE_FAILED: {type(err).__name__}"
        return ""
