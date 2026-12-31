"""Material settings: versions, safe edits, password. SYNTHETIC register, no network, no LLM."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from test_spec_web import CHOICE, SHEET, Site, error, register, upload  # noqa: F401 - fixture

from msa_backend.spec_admin import (
    AdminService,
    ItemEdit,
    PostgresVersions,
    SettingError,
    edited,
)
from msa_backend.spec_password import SCRYPT, PasswordGate
from msa_backend.spec_store import Conflict, Version
from msa_backend.spec_web import create_app, load_samples

A = "/api/spec/admin"
GLASS = f"{A}/materials/SOLAR_GLASS"
PASSWORD = "only for this test"
APP_URL = os.environ.get("MSA_DATABASE_URL")
OWNER_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")


class MemoryVersions:
    def __init__(self) -> None:
        self.rows: list[Version] = []

    def all(self) -> list[Version]:
        return list(self.rows)

    def add(self, new: Version) -> None:
        if any((r.material, r.version) == (new.material, new.version) for r in self.rows):
            raise Conflict
        self.rows.append(new)


class AdminSite(Site):
    def __init__(self, tmp: Path, register: Path) -> None:  # noqa: F811
        super().__init__(tmp, register)
        self.versions = MemoryVersions()
        self.start()

    def start(self) -> None:
        salt = b"0123456789abcdef"
        password = hashlib.scrypt(PASSWORD.encode(), salt=salt, **SCRYPT).hex()
        self.admin = AdminService(
            self.versions,
            self.settings.register_file,
            self.root / "settings",
            PasswordGate("admin", salt.hex(), password, self.clock),
            load_samples(self.settings.samples_dir),
        )
        self.app = create_app(self.settings, self.clock, admin=self.admin)

    def administrator(self) -> TestClient:
        c = self.visitor()
        assert c.post(f"{A}/unlock", json={"password": PASSWORD}).json()["unlocked"]
        return c


@pytest.fixture
def site(tmp_path: Path, register: Path) -> AdminSite:  # noqa: F811
    return AdminSite(tmp_path, register)


def body(version: int, *items: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"expected_version": version, "items": list(items), **more}


WHO = {"actor": "Chen", "reason": "New drawing"}
THICKER = {
    "ctq_id": "GL.THICKNESS",
    "limits": {"FRONT_AR": {"nominal": "3.2", "tol": "0.2"}},
}


def confirm(c: TestClient, case: dict[str, Any]) -> dict[str, Any]:
    data = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    out: dict[str, Any] = c.post(f"/api/spec/cases/{case['case_id']}/material", json=data).json()
    return out


def thickness(case: dict[str, Any]) -> str:
    return str(next(f["outcome"] for f in case["findings"] if f["ctq_id"] == "GL.THICKNESS"))


def test_without_a_change_the_review_uses_the_shipped_register(site: AdminSite) -> None:
    shipped = json.loads(site.settings.register_file.read_text("utf-8"))
    assert json.loads(site.admin.register.read_text("utf-8")) == shipped
    assert {v.version for v in site.versions.rows} == {1}
    assert len(site.versions.rows) == 5
    site.start()  # a restart does not import again
    assert len(site.versions.rows) == 5


def test_a_change_applies_to_new_reviews_only(site: AdminSite) -> None:
    c = site.administrator()
    first = confirm(c, upload(c).json())
    assert thickness(first) == "PASS"

    tried = c.post(f"{GLASS}/check", json=body(1, THICKER)).json()
    assert tried["changed"] == ["GL.THICKNESS"] and not tried["blocked"]
    assert tried["documents"] == 1
    assert [(e["ctq_id"], e["before"], e["after"]) for e in tried["effects"]] == [
        ("GL.THICKNESS", "PASS", "FAIL")
    ]
    assert c.get(GLASS).json()["version"] == 1  # a check stores nothing

    saved = c.post(GLASS, json=body(1, THICKER, **WHO)).json()
    assert saved["version"] == 2
    assert saved["versions"][0]["changed_by"] == "Chen"
    item = next(i for i in saved["items"] if i["ctq_id"] == "GL.THICKNESS")
    assert item["limits"] == {
        "FRONT_AR": {"nominal": "3.2", "tol": "0.2"},
        "REAR": {"nominal": "2.0", "tol": "0.15"},
    }
    second = confirm(c, upload(c).json())
    assert thickness(second) == "FAIL"
    again = c.get(f"/api/spec/cases/{first['case_id']}").json()
    assert thickness(again) == "PASS"  # keeps the settings it was confirmed with
    signed = {"actor": "Lin", "expected_seq": again["seq"], "ctq_id": "GL.IRON"}
    signed |= {"action": "ASK_SUPPLIER", "reason": "missing"}
    kept = c.post(f"/api/spec/cases/{first['case_id']}/reviews", json=signed).json()
    assert thickness(kept) == "PASS"
    assert thickness(confirm(c, kept)) == "FAIL"  # confirming again takes the new settings

    back = {"expected_version": 2, "version": 1, **WHO}
    restored = c.post(f"{GLASS}/restore", json=back).json()
    assert restored["version"] == 3 and restored["versions"][0]["restored_from"] == 1
    assert thickness(confirm(c, upload(c).json())) == "PASS"
    assert site.admin.register.read_text("utf-8")  # the shipped content again
    shipped = json.loads(site.settings.register_file.read_text("utf-8"))
    assert json.loads(site.admin.register.read_text("utf-8")) == shipped


def test_a_new_name_is_read_next_time(site: AdminSite) -> None:
    c = site.administrator()
    sheet = SHEET.replace(b"Thickness,", b"Gauge of the pane,")
    assert thickness(confirm(c, upload(c, sheet).json())) == "UNKNOWN"
    names = next(i for i in c.get(GLASS).json()["items"] if i["ctq_id"] == "GL.THICKNESS")
    edit = {"ctq_id": "GL.THICKNESS", "names_en": [*names["names_en"], " Gauge  of the pane "]}
    saved = c.post(GLASS, json=body(1, edit, **WHO)).json()
    assert "Gauge of the pane" in saved["items"][0]["names_en"]
    assert thickness(confirm(c, upload(c, sheet).json())) == "PASS"


def test_only_the_edited_item_may_change(site: AdminSite, monkeypatch: Any) -> None:
    c = site.administrator()
    results = AdminService._results

    def other_item_changes(self: AdminService, path: Path, sample: Any) -> Any:
        out = results(self, path, sample)
        if path != self.register:
            out["GL.IRON"]["outcome"] = "FAIL"
        return out

    monkeypatch.setattr(AdminService, "_results", other_item_changes)
    assert c.post(f"{GLASS}/check", json=body(1, THICKER)).json()["blocked"]
    assert error(c.post(GLASS, json=body(1, THICKER, **WHO))) == (409, "setting_side_effect")
    assert len(site.versions.rows) == 5


@pytest.mark.parametrize(
    ("item", "code"),
    [
        ({"ctq_id": "GL.NONE", "critical": True}, "setting_unknown"),
        ({"ctq_id": "GL.THICKNESS", "names_en": ["Iron content"]}, "setting_name_taken"),
        ({"ctq_id": "GL.THICKNESS", "names_en": ["-"]}, "setting_name"),
        ({"ctq_id": "GL.THICKNESS", "names_en": [], "names_zh": [" "]}, "setting_no_name"),
        ({"ctq_id": "GL.THICKNESS", "critical": True}, "setting_same"),
        ({"ctq_id": "GL.AR_DH_LOSS", "limits": {"REAR": {"upper": "2"}}}, "setting_unknown"),
        ({"ctq_id": "GL.IRON", "limits": {"REAR": {"upper": "abc"}}}, "setting_number"),
        ({"ctq_id": "GL.IRON", "limits": {"REAR": {"upper": "NaN"}}}, "setting_number"),
        ({"ctq_id": "GL.IRON", "limits": {"REAR": {"lower": "1"}}}, "setting_incomplete"),
        ({"ctq_id": "GL.IRON", "limits": {"REAR": {"upper": "99999"}}}, "setting_unusual"),
        (
            {"ctq_id": "GL.THICKNESS", "limits": {"REAR": {"nominal": "2", "tol": "0"}}},
            "setting_tolerance",
        ),
        ({"ctq_id": "GL.VISUAL", "limits": {"REAR": {"text": " "}}}, "setting_incomplete"),
    ],
)
def test_unsafe_edits_are_refused(site: AdminSite, item: dict[str, Any], code: str) -> None:
    r = site.administrator().post(f"{GLASS}/check", json=body(1, item))
    assert error(r) == (422, code)


def test_an_unusual_limit_needs_an_explicit_yes(site: AdminSite) -> None:
    item = {"ctq_id": "GL.IRON", "limits": {"REAR": {"upper": "99999"}}, "unusual_ok": True}
    assert site.administrator().post(f"{GLASS}/check", json=body(1, item)).status_code == 200


def test_categories_must_be_recognisable(site: AdminSite) -> None:
    c = site.administrator()
    url = f"{A}/materials/JUNCTION_BOX/check"
    rating = {"ctq_id": "JB.IP_RATING", "limits": {"SPLIT_3BOX": {"allowed": ["very good"]}}}
    assert error(c.post(url, json=body(1, rating))) == (422, "setting_category")
    rating["limits"] = {"SPLIT_3BOX": {"allowed": ["IP67", "IP68"]}}
    assert c.post(url, json=body(1, rating)).json()["changed"] == ["JB.IP_RATING"]


def test_a_shared_limit_stays_shared(site: AdminSite) -> None:
    glass = site.admin.current("SOLAR_GLASS").payload
    both = {"FRONT_AR": {"upper": "100"}, "REAR": {"upper": "100"}}
    new, changed = edited(glass, [ItemEdit(ctq_id="GL.IRON", limits=both)])
    iron = next(c for c in new["ctqs"] if c["ctq_id"] == "GL.IRON")
    assert changed == ["GL.IRON"]
    assert iron["requirement"] == {"upper": "100"} and "variant_requirements" not in iron
    # A variant with its own limit keeps it when the shared limit changes.
    rear = {"REAR": {"lower": "90"}}
    new, _ = edited(glass, [ItemEdit(ctq_id="GL.TRANSMITTANCE", limits=rear)])
    trans = next(c for c in new["ctqs"] if c["ctq_id"] == "GL.TRANSMITTANCE")
    assert trans["requirement"] == {"lower": "90"}
    assert trans["variant_requirements"] == {"FRONT_AR": {"lower": "93.5"}}
    with pytest.raises(SettingError):
        edited(glass, [ItemEdit(ctq_id="GL.IRON", limits={"NONE": {"upper": "1"}})])


def test_two_administrators_do_not_overwrite_each_other(site: AdminSite) -> None:
    c = site.administrator()
    assert c.post(GLASS, json=body(1, THICKER, **WHO)).status_code == 200
    assert error(c.post(GLASS, json=body(1, THICKER, **WHO))) == (409, "setting_changed")
    # The same moment: the other one stored version 3 between reading and writing.
    now = site.admin.current("SOLAR_GLASS")
    site.versions.add(dataclasses.replace(now, version=3))
    iron = {"ctq_id": "GL.IRON", "critical": True}
    assert error(c.post(GLASS, json=body(2, iron, **WHO))) == (409, "setting_changed")
    assert c.get(GLASS).json()["version"] == 3


def test_password_protects_every_route(site: AdminSite) -> None:
    c = site.visitor()
    assert c.get(A).json() == {"configured": True, "unlocked": False, "until": None}
    assert error(c.get(f"{A}/materials")) == (403, "admin_locked")
    assert error(c.get(GLASS)) == (403, "admin_locked")
    assert error(c.post(GLASS, json=body(1, THICKER, **WHO))) == (403, "admin_locked")
    assert error(c.post(f"{GLASS}/check", json=body(1, THICKER))) == (403, "admin_locked")
    back = {"expected_version": 1, "version": 1, **WHO}
    assert error(c.post(f"{GLASS}/restore", json=back)) == (403, "admin_locked")
    for _ in range(5):
        assert error(c.post(f"{A}/unlock", json={"password": "x"})) == (
            401,
            "admin_wrong_password",
        )
    assert error(c.post(f"{A}/unlock", json={"password": PASSWORD})) == (423, "admin_blocked")
    a = site.administrator()
    assert len(a.get(f"{A}/materials").json()) == 5
    a.post(f"{A}/lock")
    assert error(a.get(f"{A}/materials")) == (403, "admin_locked")


def test_off_by_default_and_never_in_the_cloud(
    tmp_path: Path,
    register: Path,  # noqa: F811
    monkeypatch: Any,
) -> None:
    plain = Site(tmp_path, register)
    c = plain.visitor()
    assert c.get(A).json()["configured"] is False
    assert error(c.get(f"{A}/materials")) == (503, "admin_not_configured")
    case = confirm(c, upload(c).json())
    events = c.get(f"/api/spec/cases/{case['case_id']}/events").json()
    assert "register" not in events[1]["data"]
    settings = plain.settings.model_copy(
        update={
            "admin_database_url": "postgresql://nowhere",
            "admin_password_salt_hex": "00",
            "admin_password_scrypt_hex": "00",
            "proxy_key": "k" * 32,
        }
    )
    monkeypatch.setenv("K_SERVICE", "spec")
    with pytest.raises(ValueError, match="this computer only"):
        create_app(settings)


@pytest.mark.skipif(not (APP_URL and OWNER_URL), reason="local DB opt-in")
def test_versions_in_postgres_cannot_be_changed(site: AdminSite) -> None:
    """Everything is rolled back; only the statements and the permissions are tested."""
    assert APP_URL
    code = f"ZZ_{uuid.uuid4().hex[:12].upper()}"
    payload = site.admin.current("SOLAR_GLASS").payload
    now = dataclasses.replace(site.admin.current("SOLAR_GLASS"), material=code)

    class Kept(PostgresVersions):
        """One connection that is never committed."""

    # The outer transaction makes the inner ones savepoints; without it each would be committed.
    with psycopg.connect(APP_URL) as conn, conn.transaction(force_rollback=True):

        class Same:
            def __enter__(self) -> Any:
                self.inner = conn.transaction()
                self.inner.__enter__()
                return conn

            def __exit__(self, *exc: Any) -> Any:
                return self.inner.__exit__(*exc)

        with pytest.MonkeyPatch.context() as m:
            m.setattr("msa_backend.spec_admin.psycopg.connect", lambda *_, **__: Same())
            store = Kept(APP_URL)
            store.add(now)
            store.add(dataclasses.replace(now, version=2, restored_from=1))
            with pytest.raises(Conflict):
                store.add(now)
            read = [v for v in store.all() if v.material == code]
        assert [v.version for v in read] == [1, 2]
        assert json.dumps(read[0].payload) == json.dumps(payload)  # also the order
        for sql in (
            "UPDATE core.material_setting_version SET reason='x' WHERE material_code=%s",
            "DELETE FROM core.material_setting_version WHERE material_code=%s",
        ):
            with pytest.raises(psycopg.Error), conn.transaction():
                conn.execute(sql, (code,))
    with psycopg.connect(APP_URL) as conn:
        found = "SELECT 1 FROM core.material_setting_version WHERE material_code=%s"
        assert conn.execute(found, (code,)).fetchone() is None


def test_a_requirement_with_two_different_tolerances(site: AdminSite) -> None:
    """300 -10/+30: laid over a shared requirement with one tolerance, and back again."""
    c = site.administrator()
    wide = {"nominal": "2.3", "tol_plus": "0.1", "tol_minus": "0.5"}  # 1.8 to 2.4
    item = {"ctq_id": "GL.THICKNESS", "limits": {"FRONT_AR": wide}}
    saved = c.post(GLASS, json=body(1, item, **WHO)).json()
    shown = next(i for i in saved["items"] if i["ctq_id"] == "GL.THICKNESS")["limits"]
    assert shown["FRONT_AR"] == wide
    assert shown["REAR"] == {"nominal": "2.0", "tol_plus": "0.15", "tol_minus": "0.15"}
    assert thickness(confirm(c, upload(c).json())) == "PASS"  # 2.0 ± 0.10

    narrow = wide | {"tol_plus": "0.5", "tol_minus": "0.1"}  # 2.2 to 2.8
    item = {"ctq_id": "GL.THICKNESS", "limits": {"FRONT_AR": narrow}}
    assert c.post(GLASS, json=body(2, item, **WHO)).status_code == 200
    assert thickness(confirm(c, upload(c).json())) == "FAIL"

    item = {"ctq_id": "GL.THICKNESS", "limits": {"FRONT_AR": {"nominal": "2.0", "tol": "0.15"}}}
    assert c.post(GLASS, json=body(3, item, **WHO)).status_code == 200
    assert thickness(confirm(c, upload(c).json())) == "PASS"

    for bad in ({"tol_plus": "0", "tol_minus": "0"}, {"tol_plus": "-1", "tol_minus": "2"}):
        item = {"ctq_id": "GL.THICKNESS", "limits": {"FRONT_AR": {"nominal": "2.0", **bad}}}
        assert error(c.post(GLASS, json=body(4, item, **WHO))) == (422, "setting_tolerance")
