"""Offline hard-cap tests for the authorized Kaohsiung observation."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from logistics_collector.pilot import FEEDS, MAX_REQUESTS, MAX_SLEEP_SECONDS, run_once

START = datetime(2026, 12, 17, 4, tzinfo=UTC)
XML = b"<OPEN_DATA><SHIPS><SHIP><PORT>KHH</PORT><VISA_NO>TEST</VISA_NO></SHIP></SHIPS></OPEN_DATA>"


def _manifest(directory: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((directory / "manifest.json").read_text()))


def test_24_attempt_cap_48_hour_deadline_and_raw_hash(tmp_path: Path) -> None:
    called: list[int] = []

    def fetch(feed: int) -> bytes:
        called.append(feed)
        return XML

    for round_number in range(8):
        status = run_once(tmp_path, now=START + timedelta(hours=6 * round_number), fetch=fetch)
        assert status == ("DONE" if round_number == 7 else "OK")
    assert called == list(FEEDS) * 8
    assert len(_manifest(tmp_path)["attempts"]) == MAX_REQUESTS
    assert run_once(tmp_path, now=START + timedelta(hours=48), fetch=fetch) == "DONE"
    assert len(called) == MAX_REQUESTS
    attempts = _manifest(tmp_path)["attempts"]
    assert attempts[0]["sha256"] == hashlib.sha256(XML).hexdigest()
    assert (tmp_path / attempts[0]["filename"]).read_bytes() == XML


def test_too_early_or_after_deadline_does_not_fetch(tmp_path: Path) -> None:
    calls: list[int] = []

    def fetch(feed: int) -> bytes:
        calls.append(feed)
        return XML

    assert run_once(tmp_path, now=START, fetch=fetch) == "OK"
    assert run_once(tmp_path, now=START + timedelta(hours=1), fetch=fetch) == "WAIT"
    assert run_once(tmp_path, now=START + timedelta(hours=49), fetch=fetch) == "DONE"
    assert len(calls) == 3


def test_error_stops_without_retry_and_counts_attempt(tmp_path: Path) -> None:
    calls: list[int] = []

    def fetch(feed: int) -> bytes:
        calls.append(feed)
        raise OSError("source refused")

    assert run_once(tmp_path, now=START, fetch=fetch) == "STOPPED"
    assert run_once(tmp_path, now=START + timedelta(hours=6), fetch=fetch) == "STOPPED"
    assert calls == [5]
    assert len(_manifest(tmp_path)["attempts"]) == 1
    assert _manifest(tmp_path)["attempts"][0]["error_type"] == "OSError"


def test_malformed_or_oversized_source_stops(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: b"invalid") == "STOPPED"
    assert _manifest(tmp_path)["attempts"][0]["error_type"] != ""
    another = tmp_path / "another"
    assert run_once(another, now=START, fetch=lambda _feed: b"x" * 5_000_001) == "STOPPED"
    assert _manifest(another)["attempts"][0]["error_type"] == "ValueError"


def test_reserved_attempt_after_crash_fails_closed(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    manifest = _manifest(tmp_path)
    manifest["attempts"].append({"at": START.isoformat(), "feed": 5, "status": "RESERVED"})
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert run_once(tmp_path, now=START + timedelta(hours=6), fetch=lambda _feed: XML) == "STOPPED"
    assert "interrupted" in _manifest(tmp_path)["stopped_reason"]


def test_per_feed_utc_day_cap_stops_before_fetch(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    manifest = _manifest(tmp_path)
    for _ in range(3):
        manifest["attempts"].append({"at": START.isoformat(), "feed": 5, "status": "OK"})
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    calls: list[int] = []

    def fetch(feed: int) -> bytes:
        calls.append(feed)
        return XML

    assert run_once(tmp_path, now=START + timedelta(hours=6), fetch=fetch) == "STOPPED"
    assert calls == []
    assert "cap" in _manifest(tmp_path)["stopped_reason"]


def test_repeat_sleep_is_bounded_to_recheck_wall_clock() -> None:
    from unittest.mock import patch

    from logistics_collector.pilot import repeat

    state = json.dumps(
        {
            "next_round_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "deadline": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        }
    )
    with (
        patch("logistics_collector.pilot.run_once", side_effect=["WAIT", "DONE"]),
        patch("logistics_collector.pilot.time.sleep") as sleep,
        patch("pathlib.Path.read_text", return_value=state),
    ):
        assert repeat(Path("unused")) == "DONE"
    sleep.assert_called_once()
    assert 1 <= sleep.call_args.args[0] <= MAX_SLEEP_SECONDS


def test_normal_deadline_end_persists_reason_and_stays_done(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    end = START + timedelta(hours=49)
    assert run_once(tmp_path, now=end, fetch=lambda _feed: XML) == "DONE"
    manifest = _manifest(tmp_path)
    assert manifest["stopped_reason"] == "deadline reached"
    assert manifest["final_status"] == "DONE"
    assert manifest["stopped_at"] == end.isoformat()
    # A later run reports the same normal end, not an abnormal STOPPED, and fetches nothing.
    assert run_once(tmp_path, now=end + timedelta(hours=1), fetch=lambda _feed: XML) == "DONE"


def test_request_cap_end_persists_reason(tmp_path: Path) -> None:
    for round_number in range(8):
        run_once(tmp_path, now=START + timedelta(hours=6 * round_number), fetch=lambda _f: XML)
    manifest = _manifest(tmp_path)
    assert manifest["stopped_reason"] == "request cap reached"
    assert manifest["final_status"] == "DONE"
    assert manifest["schedule_events"] == []


def test_abnormal_stop_is_marked_stopped(tmp_path: Path) -> None:
    def fetch(_feed: int) -> bytes:
        raise OSError("source refused")

    assert run_once(tmp_path, now=START, fetch=fetch) == "STOPPED"
    assert _manifest(tmp_path)["final_status"] == "STOPPED"


def test_late_round_is_recorded_as_missed_and_still_runs(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    late = START + timedelta(hours=7, minutes=49)  # due at +6 h, as in CA-029 round 2
    assert run_once(tmp_path, now=late, fetch=lambda _feed: XML) == "OK"
    (event,) = _manifest(tmp_path)["schedule_events"]
    assert event["event"] == "ROUND_MISSED"
    assert event["outcome"] == "RUN_LATE"
    assert event["due_at"] == (START + timedelta(hours=6)).isoformat()
    assert event["detected_at"] == late.isoformat()
    assert event["late_seconds"] == 6540.0
    assert len(_manifest(tmp_path)["attempts"]) == 6


def test_on_time_round_within_grace_is_not_missed(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    assert run_once(tmp_path, now=START + timedelta(hours=6, minutes=10), fetch=lambda _f: XML)
    assert _manifest(tmp_path)["schedule_events"] == []


def test_round_never_run_before_deadline_is_recorded(tmp_path: Path) -> None:
    for round_number in range(7):
        run_once(tmp_path, now=START + timedelta(hours=6 * round_number), fetch=lambda _f: XML)
    calls: list[int] = []

    def fetch(feed: int) -> bytes:
        calls.append(feed)
        return XML

    # Round 8 was due at +42 h; the process only wakes after the 48 h deadline.
    assert run_once(tmp_path, now=START + timedelta(hours=50), fetch=fetch) == "DONE"
    assert calls == []
    manifest = _manifest(tmp_path)
    (event,) = manifest["schedule_events"]
    assert event["outcome"] == "NOT_RUN_BEFORE_DEADLINE"
    assert event["due_at"] == (START + timedelta(hours=42)).isoformat()
    assert manifest["stopped_reason"] == "deadline reached"


def test_manifest_without_final_status_keeps_old_meaning(tmp_path: Path) -> None:
    assert run_once(tmp_path, now=START, fetch=lambda _feed: XML) == "OK"
    manifest = _manifest(tmp_path)
    manifest["stopped_reason"] = "source error on feed 5"
    del manifest["final_status"]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert run_once(tmp_path, now=START + timedelta(hours=6), fetch=lambda _feed: XML) == "STOPPED"
