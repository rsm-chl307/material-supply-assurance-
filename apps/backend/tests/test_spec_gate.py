"""The public SPEC service: website only, limited per visitor; offline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_spec_web import SITE, Site, error, register, upload  # noqa: F401

from msa_backend.spec_gate import CLIENT_HEADER, KEY_HEADER, Rate, network
from msa_backend.spec_web import WebSettings, create_app

KEY = "k" * 40


def visitor(site: Site, client: str = "203.0.113.7", key: str = KEY) -> TestClient:
    headers = {KEY_HEADER: key, CLIENT_HEADER: client, "Origin": SITE}
    return TestClient(site.app, base_url=SITE, headers=headers, raise_server_exceptions=False)


def start(c: TestClient) -> Any:
    r = c.get("/api/spec/session")
    if r.status_code == 200:
        c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return r


@pytest.fixture
def gated(tmp_path: Path, register: Path) -> Site:  # noqa: F811
    return Site(tmp_path, register, proxy_key=KEY, new_per_hour=2, work_per_10_min=3)


def test_only_the_website_gets_in(gated: Site) -> None:
    direct = TestClient(gated.app, base_url=SITE)
    assert direct.get("/api/spec/health").status_code == 200  # for the check after a deployment
    for key in ("", "wrong", KEY + "x"):
        r = visitor(gated, key=key).get("/api/spec/session")
        assert error(r) == (403, "website_only")
        assert r.headers["cache-control"] == "no-store"
        assert KEY not in r.text
    assert error(direct.get("/api/spec/config")) == (403, "website_only")
    assert not gated.root.exists()  # nothing was created for them
    assert start(visitor(gated)).status_code == 200


def test_new_workspaces_are_limited_per_visitor(gated: Site) -> None:
    first = visitor(gated)
    assert start(first).status_code == 200
    assert start(visitor(gated)).status_code == 200
    assert error(start(visitor(gated))) == (429, "too_many_requests")
    assert start(first).status_code == 200  # an existing workspace stays usable
    assert start(visitor(gated, "198.51.100.1")).status_code == 200  # others are not affected
    gated.clock.now += 3601
    assert start(visitor(gated)).status_code == 200


def test_changes_are_limited_but_reading_is_not(gated: Site) -> None:
    c = visitor(gated)
    start(c)
    for _ in range(3):
        assert upload(c).status_code == 201
    assert error(upload(c)) == (429, "too_many_requests")
    assert len(c.get("/api/spec/cases").json()) == 3
    gated.clock.now += 601
    assert upload(c).status_code == 201


def test_networks_and_memory_are_bounded() -> None:
    assert network("2001:db8:1:2::1") == network("2001:db8:1:2:ffff::9")
    assert network("2001:db8:1:3::1") != network("2001:db8:1:2::1")
    assert network("::ffff:203.0.113.7") == "203.0.113.7"
    assert network("not an address") == network("") == "unknown"
    now = [0.0]
    rate = Rate(1, 10, lambda: now[0])
    rate.MAX_VISITORS = 2
    assert [rate.allow(w) for w in ("a", "b", "c")] == [True, True, False]
    now[0] = 11
    assert rate.allow("c")  # old entries were dropped


def test_cloud_run_refuses_an_open_service(
    gated: Site, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = gated.settings.model_dump()
    monkeypatch.setenv("K_SERVICE", "spec-web")
    create_app(WebSettings(**base))
    for change in ({"proxy_key": ""}, {"cookie_secure": False}):
        with pytest.raises(ValueError, match="Cloud Run"):
            create_app(WebSettings(**(base | change)))
    with pytest.raises(ValueError, match="at least 32"):
        create_app(WebSettings(**(base | {"proxy_key": "short"})))
    assert KEY not in repr(gated.settings)
