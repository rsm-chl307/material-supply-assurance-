"""One shared password with a limit on wrong attempts, kept in memory for one instance."""

from __future__ import annotations

import hashlib
import hmac
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from msa_backend.errors import ApiError

SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}  # the same as the Control Tower's Copilot


@dataclass(slots=True)
class PasswordGate:
    prefix: str  # of the error codes, for example "ai" -> "ai_wrong_password"
    salt_hex: str = field(repr=False)
    scrypt_hex: str = field(repr=False)
    clock: Callable[[], float]
    unlock_s: int = 3600
    max_failures: int = 5  # per visitor
    max_failures_all: int = 30  # a visitor can always get a new cookie
    lock_s: int = 900
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    # scrypt needs 16 MB
    _hashing: threading.BoundedSemaphore = field(
        default_factory=lambda: threading.BoundedSemaphore(1), repr=False
    )
    _until: dict[str, float] = field(default_factory=dict, repr=False)
    _failed: dict[str, deque[float]] = field(default_factory=dict, repr=False)
    _failed_all: deque[float] = field(default_factory=deque, repr=False)

    def _recent(self, times: deque[float]) -> int:
        while times and self.clock() - times[0] > self.lock_s:
            times.popleft()
        return len(times)

    def _blocked(self, visitor: str) -> bool:
        own = self._failed.get(visitor)
        return (own is not None and self._recent(own) >= self.max_failures) or self._recent(
            self._failed_all
        ) >= self.max_failures_all

    def blocked(self, visitor: str) -> bool:
        with self._lock:
            return self._blocked(visitor)

    def until(self, visitor: str) -> float | None:
        """End of the unlocked time, or None if it is locked."""
        with self._lock:
            until = self._until.get(visitor, 0)
            return until if until > self.clock() else None

    def unlock(self, visitor: str, password: str) -> None:
        with self._hashing:  # one at a time, so parallel guesses cannot pass the counter
            if self.blocked(visitor):
                raise ApiError(423, f"{self.prefix}_blocked", "Too many wrong passwords; try later")
            salt = bytes.fromhex(self.salt_hex)
            got = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
            right = hmac.compare_digest(got.hex(), self.scrypt_hex.lower())
            with self._lock:
                now = self.clock()
                if not right:
                    self._failed.setdefault(visitor, deque()).append(now)
                    self._failed_all.append(now)
                    raise ApiError(
                        401, f"{self.prefix}_wrong_password", "The password is not correct"
                    )
                self._until = {k: v for k, v in self._until.items() if v > now}
                self._failed = {k: v for k, v in self._failed.items() if self._recent(v)}
                self._until[visitor] = now + self.unlock_s
                self._failed.pop(visitor, None)

    def lock(self, visitor: str) -> None:
        with self._lock:
            self._until.pop(visitor, None)
