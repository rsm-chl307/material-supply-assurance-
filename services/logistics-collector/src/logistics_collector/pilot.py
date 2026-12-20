"""Hard-capped Kaohsiung TWPort observation; raw public files stay outside Git."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from logistics_collector.providers.twport.reader import parse_snapshot

BASE_URL = "https://tpnet.twport.com.tw/IFAWeb/Reports/OpenData/GetOpenData"
FEEDS = (5, 6, 7)
MAX_REQUESTS = 24
MAX_PER_FEED_UTC_DAY = 4
DURATION = timedelta(hours=48)
INTERVAL = timedelta(hours=6)
MAX_BYTES = 5_000_000
MAX_SLEEP_SECONDS = 60.0
# A round that starts more than this after its due time, or never starts before the deadline,
# is recorded as ROUND_MISSED so sampling gaps can be audited from the manifest alone.
MISSED_GRACE = timedelta(minutes=15)


def _url(feed: int) -> str:
    if feed not in FEEDS:
        raise ValueError("unapproved feed")
    return f"{BASE_URL}?port=KHH&type={feed}"


def fetch_twport(feed: int) -> bytes:
    """One official KHH request, no retry; fail on HTTP or oversized response."""

    request = urllib.request.Request(_url(feed), headers={"User-Agent": "MSA-offline-pilot/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        if urlsplit(response.geturl()).hostname != "tpnet.twport.com.tw":
            raise ValueError("unexpected redirect host")
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("response exceeds pilot byte limit")
    return bytes(payload)


def _save_state(path: Path, state: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def _load_state(path: Path, now: datetime) -> dict[str, Any]:
    if path.exists():
        state: dict[str, Any] = json.loads(path.read_text())
        if any(attempt["status"] == "RESERVED" for attempt in state["attempts"]):
            state["stopped_reason"] = "interrupted request; no automatic retry"
            state["final_status"] = "STOPPED"
            _save_state(path, state)
        return state
    state = {
        "started_at": now.isoformat(),
        "deadline": (now + DURATION).isoformat(),
        "next_round_at": now.isoformat(),
        "rounds_completed": 0,
        "stopped_reason": None,
        "final_status": None,
        "schedule_events": [],
        "attempts": [],
        "source_pages": ["https://data.gov.tw/dataset/8157", "https://data.gov.tw/dataset/16826"],
        "license": "https://data.gov.tw/license/",
        "retention_review_after": (now + DURATION + timedelta(days=30)).isoformat(),
    }
    _save_state(path, state)
    return state


def _finish(path: Path, state: dict[str, Any], now: datetime, reason: str, status: str) -> str:
    """Persist why the pilot ended; DONE is a normal end, STOPPED an abnormal one."""

    state["stopped_reason"] = reason
    state["final_status"] = status
    state["stopped_at"] = now.isoformat()
    _save_state(path, state)
    return status


def _note_missed(state: dict[str, Any], now: datetime, outcome: str) -> None:
    """Record the due round as ROUND_MISSED when it is late beyond the grace period."""

    due = datetime.fromisoformat(state["next_round_at"])
    if now - due <= MISSED_GRACE:
        return
    events: list[dict[str, Any]] = state.setdefault("schedule_events", [])
    if any(e["event"] == "ROUND_MISSED" and e["due_at"] == due.isoformat() for e in events):
        return
    events.append(
        {
            "event": "ROUND_MISSED",
            "due_at": due.isoformat(),
            "detected_at": now.isoformat(),
            "late_seconds": round((now - due).total_seconds(), 1),
            "outcome": outcome,  # RUN_LATE or NOT_RUN_BEFORE_DEADLINE
        }
    )


def run_once(
    directory: Path, *, now: datetime, fetch: Callable[[int], bytes] = fetch_twport
) -> str:
    """Execute at most one three-feed round; reserve each attempt before network access."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / "pilot.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = directory / "manifest.json"
        state = _load_state(path, now)
        attempts: list[dict[str, Any]] = state["attempts"]
        if state["stopped_reason"]:
            # Manifests written before final_status existed only stopped abnormally.
            return str(state.get("final_status") or "STOPPED")
        deadline = datetime.fromisoformat(state["deadline"])
        if len(attempts) >= MAX_REQUESTS:
            return _finish(path, state, now, "request cap reached", "DONE")
        if state["rounds_completed"] >= MAX_REQUESTS // len(FEEDS):
            return _finish(path, state, now, "round cap reached", "DONE")
        if now >= deadline:
            if datetime.fromisoformat(state["next_round_at"]) < deadline:
                _note_missed(state, now, "NOT_RUN_BEFORE_DEADLINE")
            return _finish(path, state, now, "deadline reached", "DONE")
        if now < datetime.fromisoformat(state["next_round_at"]):
            return "WAIT"
        _note_missed(state, now, "RUN_LATE")
        for feed in FEEDS:
            today_count = sum(
                attempt["feed"] == feed and attempt["at"][:10] == now.date().isoformat()
                for attempt in attempts
            )
            if today_count >= MAX_PER_FEED_UTC_DAY or len(attempts) >= MAX_REQUESTS:
                return _finish(path, state, now, "request cap reached before full round", "STOPPED")
            attempt: dict[str, Any] = {
                "at": now.isoformat(),
                "feed": feed,
                "url": _url(feed),
                "status": "RESERVED",
            }
            attempts.append(attempt)
            _save_state(path, state)
            try:
                payload = fetch(feed)
                if len(payload) > MAX_BYTES:
                    raise ValueError("response exceeds pilot byte limit")
                rows = parse_snapshot(payload)
                digest = hashlib.sha256(payload).hexdigest()
                timestamp = now.strftime("%Y%m%dT%H%M%SZ")
                filename = f"KHH_type{feed}_{timestamp}_{len(attempts):02d}.xml"
                target = directory / filename
                temporary = target.with_suffix(".tmp")
                temporary.write_bytes(payload)
                os.replace(temporary, target)
                attempt.update(
                    status="OK",
                    filename=filename,
                    sha256=digest,
                    bytes=len(payload),
                    rows=len(rows),
                )
                _save_state(path, state)
            except Exception as exc:
                attempt.update(status="ERROR", error_type=type(exc).__name__)
                return _finish(path, state, now, f"source error on feed {feed}", "STOPPED")
        state["rounds_completed"] += 1
        state["next_round_at"] = (now + INTERVAL).isoformat()
        if len(attempts) >= MAX_REQUESTS:
            return _finish(path, state, now, "request cap reached", "DONE")
        _save_state(path, state)
        return "OK"


def repeat(directory: Path) -> str:
    """Recheck wall-clock deadlines frequently; state caps apply after a restart."""

    while True:
        now = datetime.now(UTC)
        status = run_once(directory, now=now)
        if status in {"DONE", "STOPPED"}:
            return status
        state = json.loads((directory / "manifest.json").read_text())
        next_round = datetime.fromisoformat(state["next_round_at"])
        deadline = datetime.fromisoformat(state["deadline"])
        delay = max(
            1.0,
            min(
                (next_round - now).total_seconds(),
                (deadline - now).total_seconds(),
                MAX_SLEEP_SECONDS,
            ),
        )
        time.sleep(delay)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    status = (
        repeat(args.directory) if args.repeat else run_once(args.directory, now=datetime.now(UTC))
    )
    print(status)
    return 0 if status in {"OK", "WAIT", "DONE"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
