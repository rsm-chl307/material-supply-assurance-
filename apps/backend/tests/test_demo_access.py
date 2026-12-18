"""Offline design checks for invitation and quota boundaries."""

from datetime import UTC, datetime, timedelta

import pytest

from msa_backend.demo_access import AccessDenied, DemoAccess, Invite


def test_default_closed_and_caps() -> None:
    code = "synthetic-demo-code-123"
    access = DemoAccess((Invite.from_code("one", code),), per_invite_daily=2, global_daily=3)
    at = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    with pytest.raises(AccessDenied, match="disabled"):
        access.admit(code, now=at)
    access.live_enabled = True
    assert access.admit(code, now=at) == "one"
    assert access.admit(code, now=at) == "one"
    with pytest.raises(AccessDenied, match="invite daily"):
        access.admit(code, now=at)
    assert access.admit(code, now=at + timedelta(days=1)) == "one"
    access.disable_live()
    with pytest.raises(AccessDenied, match="disabled"):
        access.admit(code, now=at + timedelta(days=1))


def test_global_cap_rejection_and_invalid_invite() -> None:
    a, b = "synthetic-code-aaaa", "synthetic-code-bbbb"
    access = DemoAccess(
        (Invite.from_code("a", a), Invite.from_code("b", b)),
        per_invite_daily=2,
        global_daily=2,
        live_enabled=True,
    )
    now = datetime.now(UTC)
    with pytest.raises(AccessDenied, match="invalid"):
        access.admit("wrong", now=now)
    access.admit(a, now=now)
    access.admit(b, now=now)
    with pytest.raises(AccessDenied, match="global daily"):
        access.admit(a, now=now)
