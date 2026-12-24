"""Where material settings are kept: versions that are only added, and two small working lists.

``FolderStore`` keeps them in files (a visitor's temporary workspace, or an account on this
computer). ``FirestoreStore`` keeps them in Firestore for the cloud service (stage M4). Neither
holds documents. Firestore is reached with its REST API and the token of the service account.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, urlencode

from msa_backend.errors import ApiError

FIRESTORE = "https://firestore.googleapis.com/v1"
TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
_NOTE = re.compile(r"[A-Za-z0-9_-]{1,80}")


def compact(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def digest(data: Any) -> str:
    return hashlib.sha256(compact(data).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Version:
    material: str
    version: int
    payload: dict[str, Any]
    reason: str
    changed_by: str
    changed_at: datetime
    restored_from: int | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "reason": self.reason,
            "changed_by": self.changed_by,
            "changed_at": self.changed_at.isoformat(),
            "restored_from": self.restored_from,
        }


class Conflict(Exception):
    """Somebody else stored this version first."""


class Versions(Protocol):
    def all(self) -> list[Version]: ...
    def add(self, new: Version) -> None: ...


class Notes(Protocol):
    """Lists that are replaced as a whole: trial results and open questions about names."""

    def read(self, name: str) -> list[dict[str, Any]]: ...
    def write(self, name: str, rows: list[dict[str, Any]]) -> None: ...


class Store(Versions, Notes, Protocol):
    def clear(self) -> None: ...


def to_json(v: Version) -> str:
    return compact({"material": v.material, "payload": v.payload, **v.summary()})


def from_json(text: str) -> Version:
    d = json.loads(text)
    return Version(
        d["material"],
        d["version"],
        d["payload"],
        d["reason"],
        d["changed_by"],
        datetime.fromisoformat(d["changed_at"]),
        d["restored_from"],
    )


def _note(name: str) -> str:
    if not _NOTE.fullmatch(name):
        raise ValueError("unexpected name")
    return name


def replace_file(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    part = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.part")
    part.write_text(text, "utf-8")
    part.replace(path)


class FolderNotes:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def read(self, name: str) -> list[dict[str, Any]]:
        path = self.folder / f"{_note(name)}.json"
        return json.loads(path.read_text("utf-8")) if path.is_file() else []

    def write(self, name: str, rows: list[dict[str, Any]]) -> None:
        replace_file(self.folder / f"{_note(name)}.json", compact(rows))


class FolderStore(FolderNotes):
    def __init__(self, folder: Path) -> None:
        super().__init__(folder / "notes")
        self._versions = folder / "versions"

    def all(self) -> list[Version]:
        rows = [from_json(p.read_text("utf-8")) for p in self._versions.glob("*.json")]
        return sorted(rows, key=lambda v: (v.material, v.version))

    def add(self, new: Version) -> None:
        self._versions.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self._versions / f"{_note(f'{new.material}-{new.version}')}.json"
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(to_json(new))
        except FileExistsError as exc:
            raise Conflict from exc

    def clear(self) -> None:
        for folder in (self._versions, self.folder):
            shutil.rmtree(folder, ignore_errors=True)


# ------------------------------------------------------------------------------ Firestore

# method, URL, headers, body -> status, body
Send = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


def send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    request = urllib.request.Request(url, body, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except OSError as exc:
        raise ApiError(503, "store_unavailable", "The saved settings cannot be reached") from exc


class Firestore:
    """The few document operations needed here. Every document has one text field, ``json``."""

    def __init__(self, project: str, send: Send = send) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", project):
            raise ValueError("not a Google Cloud project id")
        self._root = f"{FIRESTORE}/projects/{project}/databases/(default)/documents"
        self._send = send
        self._token: tuple[str, float] = ("", 0.0)
        self._lock = threading.Lock()

    def _auth(self) -> str:
        with self._lock:
            value, until = self._token
            if time.monotonic() >= until:
                status, raw = self._send("GET", TOKEN_URL, {"Metadata-Flavor": "Google"}, None)
                if status != 200:
                    raise ApiError(503, "store_unavailable", "No access to the saved settings")
                data = json.loads(raw)
                value = str(data["access_token"])
                self._token = (value, time.monotonic() + max(0, data["expires_in"] - 120))
            return value

    def _call(
        self, method: str, path: str, query: dict[str, str], text: str | None = None
    ) -> tuple[int, dict[str, Any]]:
        headers = {"Authorization": f"Bearer {self._auth()}", "Content-Type": "application/json"}
        body = None
        if text is not None:
            body = json.dumps({"fields": {"json": {"stringValue": text}}}).encode()
        url = f"{self._root}/{quote(path)}" + (f"?{urlencode(query)}" if query else "")
        status, raw = self._send(method, url, headers, body)
        if status not in (200, 404, 409):
            raise ApiError(503, "store_unavailable", f"Saved settings: HTTP {status}")
        return status, json.loads(raw or b"{}")

    def get(self, path: str) -> str | None:
        status, data = self._call("GET", path, {})
        return None if status == 404 else str(data["fields"]["json"]["stringValue"])

    def create(self, folder: str, name: str, text: str) -> bool:
        """False if it already exists; nothing is replaced."""
        status, _ = self._call("POST", folder, {"documentId": name}, text)
        if status == 404:  # there is no database
            raise ApiError(503, "store_unavailable", "Saved settings: no database")
        return status == 200

    def put(self, path: str, text: str) -> None:
        if self._call("PATCH", path, {}, text)[0] != 200:
            raise ApiError(503, "store_unavailable", "Saved settings: not written")

    def list(self, folder: str) -> dict[str, str]:
        out: dict[str, str] = {}
        page = ""
        while True:
            query = {"pageSize": "100"} | ({"pageToken": page} if page else {})
            status, data = self._call("GET", folder, query)
            if status != 200:
                raise ApiError(503, "store_unavailable", "Saved settings: cannot be listed")
            for d in data.get("documents", []):
                out[d["name"].rsplit("/", 1)[1]] = d["fields"]["json"]["stringValue"]
            page = data.get("nextPageToken", "")
            if not page:
                return out

    def delete(self, path: str) -> None:
        self._call("DELETE", path, {})


class FirestoreStore:
    def __init__(self, db: Firestore, account: str) -> None:
        self._db, self._home = db, f"spec_accounts/{_note(account)}"

    def all(self) -> list[Version]:
        rows = [from_json(t) for t in self._db.list(f"{self._home}/versions").values()]
        return sorted(rows, key=lambda v: (v.material, v.version))

    def add(self, new: Version) -> None:
        name = _note(f"{new.material}-{new.version}")
        if not self._db.create(f"{self._home}/versions", name, to_json(new)):
            raise Conflict

    def read(self, name: str) -> list[dict[str, Any]]:
        text = self._db.get(f"{self._home}/notes/{_note(name)}") or "[]"
        rows: list[dict[str, Any]] = json.loads(text)
        return rows

    def write(self, name: str, rows: list[dict[str, Any]]) -> None:
        self._db.put(f"{self._home}/notes/{_note(name)}", compact(rows))

    def clear(self) -> None:
        for folder in (f"{self._home}/notes", f"{self._home}/versions"):
            for name in self._db.list(folder):
                self._db.delete(f"{folder}/{name}")
