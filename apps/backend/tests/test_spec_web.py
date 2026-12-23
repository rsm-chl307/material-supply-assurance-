"""Website mode of the SPEC review: private, temporary workspaces and offline files."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections.abc import Iterator
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from msa_backend.spec_web import WebSettings, create_app

SITE = "https://site.example"
SHEET = "Solar glass SG-111AR\nProperty,Unit,Guaranteed value\nThickness,mm,2.0 ± 0.10\n".encode()
CHOICE = {
    "family": "SOLAR_GLASS",
    "variant": "FRONT_AR",
    "genre": "SUPPLIER_DATASHEET",
    "product": "SG-111AR",
    "lot": None,
}


@pytest.fixture(scope="module")
def register() -> Iterator[Path]:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        yield Path(p)


class Clock:
    now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


class Site:
    """The running service and its visitors."""

    def __init__(self, tmp: Path, register: Path, **kw: Any) -> None:
        samples = tmp / "samples"
        samples.mkdir()
        (samples / "glass.csv").write_bytes(SHEET)
        entry = {"id": "glass", "file": "glass.csv", "choice": CHOICE}
        entry["sha256"] = hashlib.sha256(SHEET).hexdigest()
        (samples / "samples.json").write_text(json.dumps({"samples": [entry]}))
        self.root, self.clock = tmp / "visitors", Clock()
        self.settings = WebSettings(
            root=self.root, register_file=register, samples_dir=samples, origins=SITE, **kw
        )
        self.app = create_app(self.settings, self.clock)

    def visitor(self) -> TestClient:
        c = TestClient(self.app, base_url=SITE, raise_server_exceptions=False)
        r = c.get("/api/spec/session")
        assert r.status_code == 200, r.text
        c.headers.update({"X-CSRF-Token": r.json()["csrf_token"], "Origin": SITE})
        return c


@pytest.fixture
def site(tmp_path: Path, register: Path) -> Site:
    return Site(tmp_path, register)


def upload(
    c: TestClient,
    content: bytes = SHEET,
    name: str = "a.csv",
    origin: str | None = "SYNTHETIC",
    **headers: str,
) -> Any:
    params = {"filename": name, "actor": "Lin"}
    if origin is not None:
        params["data_origin"] = origin
    return c.post(
        "/api/spec/cases",
        params=params,
        content=content,
        headers={"content-type": "application/octet-stream", **headers},
    )


def error(r: Any) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def test_sample_from_start_to_result(site: Site) -> None:
    c = site.visitor()
    offered = c.get("/api/spec/config").json()["samples"]
    assert offered == [{"id": "glass", "file": "glass.csv", "group": "basic", **CHOICE}]
    case = c.post("/api/spec/samples/glass", params={"actor": "Lin"}).json()
    assert case["status"] == "WAITING_MATERIAL"  # the visitor still confirms the material
    assert case["data_origin"] == "SYNTHETIC"
    assert case["findings"] == []
    body = {"actor": "Lin", "expected_seq": case["seq"], **case["suggested"]}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    outcomes = {f["ctq_id"]: f["outcome"] for f in case["findings"]}
    assert outcomes["GL.THICKNESS"] == "PASS"
    assert error(c.post("/api/spec/samples/none", params={"actor": "Lin"})) == (
        404,
        "sample_not_found",
    )


def test_upload_without_source_choice_keeps_provenance_unverified(site: Site) -> None:
    c = site.visitor()
    case = upload(c, origin=None).json()
    assert case["data_origin"] == "UNVERIFIED"
    assert c.get(f"/api/spec/cases/{case['case_id']}").json()["data_origin"] == "UNVERIFIED"
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    result = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body)
    assert result.status_code == 200, result.text
    assert result.json()["findings"]


def test_upload_is_not_limited_to_sample_or_public_provenance(site: Site) -> None:
    c = site.visitor()
    case = upload(c, origin="REAL_OBSERVED").json()
    assert case["data_origin"] == "REAL_OBSERVED"


def test_visitors_cannot_see_each_other(site: Site) -> None:
    a, b = site.visitor(), site.visitor()
    case = upload(a).json()
    assert len(a.get("/api/spec/cases").json()) == 1
    assert b.get("/api/spec/cases").json() == []
    assert error(b.get(f"/api/spec/cases/{case['case_id']}")) == (404, "case_not_found")
    ask = {"actor": "Wu", "expected_seq": 1, **CHOICE}
    r = b.post(f"/api/spec/cases/{case['case_id']}/material", json=ask)
    assert error(r) == (404, "case_not_found")


def test_no_workspace_no_access(site: Site) -> None:
    c = TestClient(site.app, base_url=SITE)
    for path in ("config", "cases", "cases/" + "0" * 32, "cases/" + "0" * 32 + "/events"):
        assert error(c.get(f"/api/spec/{path}")) == (401, "session_required")
    c.cookies.set("spec_session", "../../etc")
    assert error(c.get("/api/spec/cases")) == (401, "session_required")
    assert not site.root.exists()  # looking around stores nothing


def test_the_cookie_is_protected_and_not_stored(site: Site) -> None:
    c = TestClient(site.app, base_url=SITE)
    cookie = c.get("/api/spec/session").headers["set-cookie"]
    for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/spec"):
        assert flag in cookie
    token = c.cookies["spec_session"]
    names = [str(p) for p in site.root.rglob("*")]
    assert names
    assert not any(token in n for n in names)


def test_changes_need_token_and_origin(site: Site) -> None:
    c = site.visitor()
    assert error(upload(c, SHEET, "a.csv", **{"X-CSRF-Token": "wrong"})) == (403, "csrf_failed")
    assert error(upload(c, Origin="https://evil.example")) == (403, "origin_not_allowed")
    r = c.delete("/api/spec/session", headers={"Origin": "null"})
    assert error(r) == (403, "origin_not_allowed")
    assert c.get("/api/spec/cases").json() == []


def test_visitor_can_delete_everything(site: Site) -> None:
    a, b = site.visitor(), site.visitor()
    upload(a), upload(b)
    assert a.delete("/api/spec/session").json() == {"deleted": True}
    assert error(a.get("/api/spec/cases")) == (401, "session_required")
    assert len(b.get("/api/spec/cases").json()) == 1
    assert len(list(site.root.iterdir())) == 1


def test_idle_workspace_is_deleted(site: Site) -> None:
    a = site.visitor()
    upload(a)
    site.clock.now += site.settings.idle_s - 1
    assert len(a.get("/api/spec/cases").json()) == 1  # activity restarts the period
    site.clock.now += site.settings.idle_s + 1
    b = site.visitor()
    assert len(list(site.root.iterdir())) == 1
    assert error(a.get("/api/spec/cases")) == (401, "session_required")
    assert b.get("/api/spec/cases").json() == []


def test_foreign_directories_are_never_deleted(site: Site) -> None:
    for name in ("notes", "f" * 64):  # the second has the right name but no mark of ours
        (site.root / name).mkdir(parents=True)
    site.clock.now += 10 * site.settings.idle_s
    site.visitor()
    assert (site.root / "notes").is_dir()
    assert (site.root / ("f" * 64)).is_dir()


def test_limits(tmp_path: Path, register: Path) -> None:
    site = Site(tmp_path, register, max_workspaces=1, max_documents=1, max_upload_mb=1)
    a = site.visitor()
    assert error(upload(a, b"a" * (1024 * 1024 + 1))) == (413, "file_too_large")
    assert upload(a).status_code == 201
    assert error(upload(a)) == (409, "too_many_documents")
    c = TestClient(site.app, base_url=SITE)
    assert error(c.get("/api/spec/session")) == (503, "busy")  # an active visitor stays
    site.clock.now += 601
    assert c.get("/api/spec/session").status_code == 200
    assert error(a.get("/api/spec/cases")) == (401, "session_required")


def test_total_size_limit(tmp_path: Path, register: Path) -> None:
    site = Site(tmp_path, register, max_total_mb=1)
    a, b = site.visitor(), site.visitor()
    text = SHEET + b"\n" * 700_000
    assert upload(a, text).status_code == 201
    assert error(upload(b, text)) == (503, "busy")
    assert not list(site.root.glob("*/cases/*/source.csv"))[1:]


def test_unreadable_and_slow_files(
    site: Site, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    c = site.visitor()
    assert error(upload(c, b"%PDF-1.7 broken", "a.pdf")) == (422, "unreadable_file")

    def slow(*_: Any, **kw: Any) -> None:
        raise subprocess.TimeoutExpired("probe", kw["timeout"])

    monkeypatch.setattr(subprocess, "run", slow)
    assert error(upload(c)) == (422, "too_complex")
    assert c.get("/api/spec/cases").json() == []


def test_probe_checks_the_page_count(tmp_path: Path, register: Path) -> None:
    from PIL import Image

    pages = [Image.new("RGB", (60, 60)) for _ in range(3)]
    path = tmp_path / "a.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    run = [sys.executable, "-m", "msa_backend.spec_probe", str(path), str(register)]
    assert subprocess.run([*run, "3"], check=False).returncode == 0
    assert subprocess.run([*run, "2"], check=False).returncode == 2


def test_only_the_review_is_reachable(site: Site) -> None:
    c = site.visitor()
    for path in ("/docs", "/openapi.json", "/spec/config", "/contracts", "/replay", "/health"):
        assert c.get(path).status_code == 404
    r = c.get("/api/spec/health")
    assert r.json()["status"] == "ok"
    assert r.headers["x-frame-options"] == "DENY"


def test_a_changed_sample_stops_the_start(site: Site) -> None:
    folder = site.settings.samples_dir
    assert folder is not None
    (folder / "glass.csv").write_bytes(SHEET + b"x")
    with pytest.raises(ValueError, match="does not match its hash"):
        create_app(site.settings)
