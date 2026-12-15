"""Readiness probes. Only connectivity is checked; no tables are read or written."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import psycopg


@dataclass(frozen=True)
class ProbeResult:
    reachable: bool
    # Short, non-sensitive reason (exception class name only, never the message: libpq messages
    # can include host names and user names).
    detail: str | None = None


class DatabaseProbe(Protocol):
    def __call__(self, url: str, timeout_s: float) -> ProbeResult: ...


def postgres_probe(url: str, timeout_s: float) -> ProbeResult:
    """Open a connection, run ``SELECT 1``, close. ``timeout_s`` bounds the connect phase.

    libpq treats connect_timeout values below 2 s as 2 s.
    """
    conninfo = url.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(
            conninfo,
            connect_timeout=max(1, round(timeout_s)),
            options=f"-c statement_timeout={int(timeout_s * 1000)}",
            autocommit=True,
        ) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        return ProbeResult(reachable=False, detail=type(exc).__name__)
    return ProbeResult(reachable=True)
