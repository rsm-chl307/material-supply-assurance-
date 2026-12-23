"""Who may reach the public SPEC service: only the website's proxy, at a limited rate per visitor.

The Cloud Run address is public. The website's proxy adds a secret key to every request, so a
caller who goes around the website is refused. It also names the visitor's network address. That
address is trusted only together with the key, is kept in memory as a salted hash, and serves
only to limit how much one visitor can use. There are no accounts.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import threading
from collections import deque
from collections.abc import Callable

from msa_backend.errors import ApiError

KEY_HEADER = "X-Spec-Proxy-Key"
CLIENT_HEADER = "X-Spec-Client"
MIN_KEY = 32


def network(address: str) -> str:
    """One IPv6 user holds a whole /64, so the last half of the address is ignored."""
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return "unknown"  # shares one allowance
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


class Rate:
    """At most ``limit`` events per ``window_s`` and visitor."""

    MAX_VISITORS = 5_000

    def __init__(self, limit: int, window_s: int, clock: Callable[[], float]) -> None:
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def allow(self, who: str) -> bool:
        now = self.clock()
        with self._lock:
            if who not in self._events and len(self._events) >= self.MAX_VISITORS:
                old = now - self.window_s
                self._events = {k: v for k, v in self._events.items() if v and v[-1] > old}
                if len(self._events) >= self.MAX_VISITORS:
                    return False
            events = self._events.setdefault(who, deque())
            while events and events[0] <= now - self.window_s:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True


class Gate:
    def __init__(
        self, key: str, new_per_hour: int, work_per_10_min: int, clock: Callable[[], float]
    ) -> None:
        if len(key) < MIN_KEY:
            raise ValueError(f"the proxy key needs at least {MIN_KEY} characters")
        self._key = key.encode()
        self._salt = secrets.token_bytes(16)
        self._new = Rate(new_per_hour, 3600, clock)
        self._work = Rate(work_per_10_min, 600, clock)

    def check(self, key: str, client: str, method: str, creates: bool) -> None:
        """``creates``: the request would open a new workspace."""
        if not hmac.compare_digest(key.encode(), self._key):
            raise ApiError(403, "website_only", "This service is only available on the website")
        who = hashlib.sha256(self._salt + network(client).encode()).hexdigest()
        rate = self._new if creates else self._work if method not in ("GET", "HEAD") else None
        if rate is not None and not rate.allow(who):
            raise ApiError(429, "too_many_requests", "Too many requests; try again later")
