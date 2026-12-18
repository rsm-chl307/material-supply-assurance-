"""Offline demo admission policy; production storage and identity remain unbound."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock


class AccessDenied(ValueError):
    """A live demo attempt is not authorized."""


@dataclass(frozen=True, slots=True)
class Invite:
    invite_id: str
    code_sha256: str
    active: bool = True

    @classmethod
    def from_code(cls, invite_id: str, code: str) -> Invite:
        if not invite_id or len(code) < 16:
            raise ValueError("invite id and a code of at least 16 characters are required")
        return cls(invite_id, hashlib.sha256(code.encode()).hexdigest())


@dataclass(slots=True)
class DemoAccess:
    """Process-local design fixture; never use as a distributed quota ledger."""

    invites: tuple[Invite, ...]
    per_invite_daily: int
    global_daily: int
    live_enabled: bool = False
    _counts: dict[tuple[str, str], int] = field(default_factory=dict, init=False)
    _global: dict[str, int] = field(default_factory=dict, init=False)
    _lock: Lock = field(default_factory=Lock, init=False)

    def __post_init__(self) -> None:
        if self.per_invite_daily < 1 or self.global_daily < 1:
            raise ValueError("daily caps must be positive")
        if len({invite.invite_id for invite in self.invites}) != len(self.invites):
            raise ValueError("duplicate invite id")

    def admit(self, code: str, *, now: datetime) -> str:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("UTC-aware time is required")
        day = now.astimezone(UTC).date().isoformat()
        with self._lock:
            if not self.live_enabled:
                raise AccessDenied("live mode is disabled")
            digest = hashlib.sha256(code.encode()).hexdigest()
            invite = next(
                (
                    i
                    for i in self.invites
                    if i.active and hmac.compare_digest(i.code_sha256, digest)
                ),
                None,
            )
            if invite is None:
                raise AccessDenied("invalid invite")
            key = (day, invite.invite_id)
            if self._counts.get(key, 0) >= self.per_invite_daily:
                raise AccessDenied("invite daily cap reached")
            if self._global.get(day, 0) >= self.global_daily:
                raise AccessDenied("global daily cap reached")
            self._counts[key] = self._counts.get(key, 0) + 1
            self._global[day] = self._global.get(day, 0) + 1
            return invite.invite_id

    def disable_live(self) -> None:
        """A local operator can stop new admissions immediately."""
        with self._lock:
            self.live_enabled = False
