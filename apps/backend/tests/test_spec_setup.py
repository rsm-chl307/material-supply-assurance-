"""A new material from its name to a finished trial. Fake model, SYNTHETIC documents."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_spec_admin import WHO, A, AdminSite
from test_spec_ai import PASSWORD as AI_PASSWORD
from test_spec_ai import model  # noqa: F401 - fixture
from test_spec_web import error, register, upload  # noqa: F401 - fixture

from msa_backend.spec_admin import TRIAL
from msa_backend.spec_ai import AiService, AiSettings
from msa_backend.spec_password import SCRYPT
from msa_backend.spec_web import create_app

COMPANY = "Backsheet company specification\nProperty,Unit,Limit\nThickness,mm,0.30 ± 0.03\n"
SHEET = (
    "Backsheet BS-100 data sheet\nProperty,Unit,Guaranteed value\n"
    "Overall gauge,mm,0.30 ± 0.02\nPeel strength,N/cm,≥ 60\n"
)
CHOICE = {
    "family": "BACKSHEET",
    "variant": "STANDARD",
    "genre": "SUPPLIER_DATASHEET",
    "product": "BS-100",
    "lot": None,
}


def proposed(name: str, zh: str, comparison: str, unit: str, names: Any, limit: Any = None) -> Any:
    return {
        "name_en": name,
        "name_zh": zh,
        "kind": "NUMBER",
        "comparison": comparison,
        "unit": unit,
        "other_unit": None,
        "names": names,
        "company_limit": limit,
    }


REPLY = {
    "material_en": "Backsheet",
    "material_zh": "背板",
    "items": [
        proposed(
            "Thickness",
            "厚度",
            "TOLERANCE",
            "mm",
            [
                {"text": "Overall gauge", "row_id": "D2R2"},
                {"text": "Film thickness", "row_id": None},
            ],
            {"row_id": "D1R2", "value_text": "0.30 ± 0.03"},
        ),
        proposed("Peel strength", "剝離強度", "AT_LEAST", "N/cm", []),
    ],
}


class SetupSite(AdminSite):
    def __init__(self, tmp: Path, register: Path, model: Any) -> None:  # noqa: F811
        self.model = model
        super().__init__(tmp, register)

    def start(self) -> None:
        super().start()
        salt = b"0123456789abcdef"
        settings = AiSettings(
            enabled=True,
            password_salt_hex=salt.hex(),
            password_scrypt_hex=hashlib.scrypt(AI_PASSWORD.encode(), salt=salt, **SCRYPT).hex(),
            ledger=self.root.parent / "ledger.sqlite3",
            api_url=self.model.url,
        )
        ai = AiService(settings, self.clock, {"OPENAI_API_KEY": "not-a-key"})
        self.app = create_app(self.settings, self.clock, ai, self.admin)


@pytest.fixture
def site(tmp_path: Path, register: Path, model: Any) -> SetupSite:  # noqa: F811
    model.setup = REPLY
    return SetupSite(tmp_path, register, model)


def add(c: TestClient, setup: str, name: str, kind: str, text: str) -> Any:
    return c.post(
        f"{A}/setups/{setup}/files",
        params={"filename": name, "kind": kind},
        content=text.encode(),
        headers={"content-type": "application/octet-stream"},
    )


def begin(c: TestClient, name: str = "背板") -> str:
    r = c.post(f"{A}/setups", json={"name": name})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def ready(c: TestClient) -> str:
    """A draft from two documents, with every question answered."""
    setup = begin(c)
    assert add(c, setup, "own.csv", "COMPANY_SPEC", COMPANY).status_code == 201
    assert add(c, setup, "bs.csv", "SUPPLIER_DATASHEET", SHEET).status_code == 201
    d = c.post(f"{A}/setups/{setup}/propose", json={"consent": True}).json()
    d["items"][0]["limit_confirmed"] = True
    d["items"][0]["names"][0]["answer"] = "YES"
    d["items"][0]["names"][1]["answer"] = "LATER"
    d["items"][1] |= {"limits": {"lower": "40"}, "limit_confirmed": True, "critical": True}
    keys = ("name_en", "name_zh", "items")
    assert c.put(f"{A}/setups/{setup}", json={k: d[k] for k in keys}).status_code == 200
    return setup


def started(c: TestClient) -> dict[str, Any]:
    r = c.post(f"{A}/setups/{ready(c)}/start", json=WHO)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def confirm(c: TestClient, case: dict[str, Any], **more: Any) -> Any:
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE, **more}
    return c.post(f"/api/spec/cases/{case['case_id']}/material", json=body)


def act(c: TestClient, case: dict[str, Any], item: str, action: str, **more: Any) -> dict[str, Any]:
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": item, "action": action}
    r = c.post(f"/api/spec/cases/{case['case_id']}/reviews", json=body | {"reason": "seen"} | more)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def outcome(case: dict[str, Any]) -> dict[str, str]:
    return {f["ctq_id"]: f["outcome"] for f in case["findings"]}


def test_from_a_name_to_a_review_in_trial_mode(site: SetupSite) -> None:
    c = site.administrator()
    setup = ready(c)
    d = c.get(f"{A}/setups/{setup}").json()
    assert (d["name_en"], d["name_zh"]) == ("Backsheet", "背板")
    assert d["items"][0]["limits"] == {"nominal": "0.3", "tol": "0.03"}
    assert d["items"][0]["names"][0]["source"]["file"] == "bs.csv"
    assert d["items"][0]["names"][1]["source"] is None
    assert d["ai"]["usd"] > 0 and len(site.model.payloads) == 1

    products = {f["stored"]: "BS-100" for f in d["files"]}
    tried = c.post(f"{A}/setups/{setup}/check", json={"products": products}).json()
    assert not tried["blocked"]
    assert {r["ctq_id"]: r["quote"][:13] for r in tried["readings"]} == {
        "BA.THICKNESS": "Overall gauge",
        "BA.PEEL_STRENGTH": "Peel strength",
    }
    assert tried["documents"] == [{"file": "bs.csv", "read": 2, "unclear": [], "missing": []}]
    broken = SHEET.replace("≥ 60", "‡ 60").replace(
        "Overall gauge", "Dicke"
    )  # a symbol lost in a PDF font
    assert add(c, setup, "broken.csv", "SUPPLIER_DATASHEET", broken).status_code == 201
    stored = c.get(f"{A}/setups/{setup}").json()["files"][-1]["stored"]
    tried = c.post(f"{A}/setups/{setup}/check", json={"products": {stored: "BS-100"}}).json()
    assert [u["ctq_id"] for u in tried["documents"][0]["unclear"]] == ["BA.PEEL_STRENGTH"]
    assert [u["ctq_id"] for u in tried["documents"][0]["missing"]] == ["BA.THICKNESS"]
    view = c.post(f"{A}/setups/{setup}/start", json=WHO).json()
    assert (view["code"], view["version"]) == ("BACKSHEET", 1)
    assert view["trial"]["documents"] == 0 and not view["trial"]["can_finish"]
    assert not (site.admin.folder / "setups" / setup).exists()  # with the uploaded files
    assert c.get("/api/spec/config").json()["families"]["BACKSHEET"]["trial"] is True

    case = upload(c, SHEET.encode(), "bs.csv").json()
    assert case["material_guess"]["proposed"] == ["BACKSHEET"]
    assert error(confirm(c, case)) == (422, "supplier_required")
    case = confirm(c, case, supplier="Alpha").json()
    assert set(outcome(case).values()) == {"NEEDS_REVIEW"}
    assert case["outcome"] == "NEEDS_REVIEW" and len(case["open_items"]) == 2
    case = act(c, case, "BA.THICKNESS", "CONFIRM")
    assert outcome(case) == {"BA.PEEL_STRENGTH": "NEEDS_REVIEW", "BA.THICKNESS": "PASS"}
    case = act(c, case, "BA.PEEL_STRENGTH", "CONFIRM")
    assert case["outcome"] == "PASS"
    end = {"actor": "Wu", "expected_seq": case["seq"]}
    assert c.post(f"/api/spec/cases/{case['case_id']}/sign-off", json=end).status_code == 200
    trial = c.get(f"{A}/materials/BACKSHEET").json()["trial"]
    assert (trial["documents"], trial["suppliers"], trial["readings"]) == (1, 1, 2)
    finish = {"expected_version": 1, **WHO}
    url = f"{A}/materials/BACKSHEET/finish-trial"
    assert error(c.post(url, json=finish)) == (409, "trial_not_enough")


def test_a_trial_ends_only_with_enough_correct_readings(site: SetupSite) -> None:
    c = site.administrator()
    started(c)
    log = site.admin.folder / "trial-BACKSHEET.jsonl"

    def write(n: int, suppliers: int, wrong: bool = False) -> None:
        items = {f"I{k}": True for k in range(4)} | {"BA.PEEL_STRENGTH": not wrong}
        rows = [
            {"sha256": str(i), "supplier": str(i % suppliers), "items": items} for i in range(n)
        ]
        log.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")

    for n, suppliers, wrong, done in ((9, 3, 0, 0), (10, 2, 0, 0), (10, 3, 1, 0), (10, 3, 0, 1)):
        write(n, suppliers, bool(wrong))
        assert site.admin.progress("BACKSHEET")["can_finish"] is bool(done)
    log.write_text(log.read_text("utf-8") * 3, "utf-8")  # the same documents again
    assert site.admin.progress("BACKSHEET")["documents"] == TRIAL["documents"]
    url = f"{A}/materials/BACKSHEET"
    done = c.post(f"{url}/finish-trial", json={"expected_version": 1, **WHO}).json()
    assert done["trial"] is None and done["version"] == 2
    case = confirm(c, upload(c, SHEET.encode(), "bs.csv").json()).json()
    assert outcome(case)["BA.THICKNESS"] == "PASS"
    back = c.post(f"{url}/restore", json={"expected_version": 2, "version": 1, **WHO}).json()
    assert back["trial"] is not None


def test_names_are_learned_only_after_a_yes(site: SetupSite) -> None:
    c = site.administrator()
    started(c)
    asked = c.get(f"{A}/questions").json()
    assert [(q["name"], q["item_zh"]) for q in asked] == [("Film thickness", "厚度")]
    learn = site.app.state.spec_setup.learn
    learn("BACKSHEET", "BA.THICKNESS", "Film Thickness", "x.pdf", "q")  # asked before
    learn("BACKSHEET", "BA.THICKNESS", "Overall gauge", "x.pdf", "q")  # known
    learn("BACKSHEET", "BA.PEEL_STRENGTH", "Bond force", "x.pdf", "Bond force 60")
    asked = c.get(f"{A}/questions").json()
    assert [q["name"] for q in asked] == ["Film thickness", "Bond force"]
    left = c.post(f"{A}/questions/{asked[0]['id']}", json={"yes": False, "actor": "Chen"}).json()
    assert [q["name"] for q in left] == ["Bond force"]
    assert c.get(f"{A}/materials/BACKSHEET").json()["version"] == 1
    assert (
        c.post(f"{A}/questions/{asked[1]['id']}", json={"yes": True, "actor": "Chen"}).json() == []
    )
    view = c.get(f"{A}/materials/BACKSHEET").json()
    assert view["version"] == 2 and "Bond force" in view["items"][1]["names_en"]
    assert view["trial"] is not None
    again = c.post(f"{A}/questions/{asked[1]['id']}", json={"yes": True, "actor": "Chen"})
    assert error(again) == (404, "question_not_found")
    learn("BACKSHEET", "BA.THICKNESS", "Film thickness", "y.pdf", "q")  # answered No: not again
    assert c.get(f"{A}/questions").json() == []


def test_an_accepted_ai_value_asks_about_its_name(site: SetupSite) -> None:
    c = site.administrator()
    started(c)
    sheet = "Backsheet BS-100\nWe promise that it has min. 60 N/cm Peel strength.\n"
    case = confirm(c, upload(c, sheet.encode(), "s.csv").json(), supplier="Beta").json()
    assert c.post("/api/spec/ai/unlock", json={"password": AI_PASSWORD}).status_code == 200
    body = {"actor": "Lin", "expected_seq": case["seq"]}
    done = c.post(f"/api/spec/cases/{case['case_id']}/ai", json=body | {"consent": True}).json()
    peel = next(i for i in done["items"] if i["ctq_id"] == "BA.PEEL_STRENGTH")
    assert peel["result"] in ("FILLED", "WARNED")
    body |= {"ctq_id": peel["ctq_id"], "reason": "seen"}
    body |= {"confirmed_warnings": [w["code"] for w in peel["warnings"]]}
    r = c.post(f"/api/spec/cases/{case['case_id']}/ai/accept", json=body)
    assert r.status_code == 200, r.text
    assert outcome(r.json())["BA.PEEL_STRENGTH"] == "PASS"  # a person accepted it
    names = [q["name"] for q in c.get(f"{A}/questions").json()]
    assert names == ["Film thickness"]  # a sentence has no clear name; nothing is guessed


def test_without_documents_or_ai_everything_can_be_typed(site: SetupSite) -> None:
    c = site.administrator()
    setup = begin(c, "Backsheet")
    item = {"name_en": "Thickness", "shape": "MIN", "unit": "mm", "critical": True}
    item |= {"limits": {"lower": "0.3"}, "limit_confirmed": True}
    body = {"name_en": "Backsheet", "name_zh": "", "items": [item]}
    assert c.put(f"{A}/setups/{setup}", json=body).status_code == 200
    view = c.post(f"{A}/setups/{setup}/start", json=WHO).json()
    assert view["items"][0]["limits"] == {"STANDARD": {"lower": "0.3"}}
    assert site.model.payloads == []
    again = begin(c, "Backsheet")
    c.put(f"{A}/setups/{again}", json=body)
    assert error(c.post(f"{A}/setups/{again}/start", json=WHO)) == (409, "setup_exists")


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"limits": None}, "setup_limit_open"),
        ({"limit_confirmed": False}, "setup_limit_open"),
        ({"unit": "OTHER"}, "setup_unit"),
        ({"names": [{"text": "Gauge", "answer": None}]}, "setup_names_open"),
        ({"names": [{"text": "Peel", "answer": "YES"}]}, "setup_name_twice"),
        ({"name_en": "", "name_zh": ""}, "setup_item_name"),
        ({"limits": {"lower": "-1"}}, "setting_unusual"),
        ({"limits": {"lower": "x"}}, "setting_number"),
    ],
)
def test_an_incomplete_draft_cannot_start(site: SetupSite, change: Any, code: str) -> None:
    c = site.administrator()
    setup = begin(c, "Backsheet")
    ok = {"shape": "MIN", "unit": "mm", "limits": {"lower": "1"}, "limit_confirmed": True}
    items = [{"name_en": "Thickness", **ok, **change}, {"name_en": "Peel", **ok}]
    c.put(f"{A}/setups/{setup}", json={"name_en": "Backsheet", "name_zh": "", "items": items})
    assert error(c.post(f"{A}/setups/{setup}/start", json=WHO)) == (422, code)
    assert len(site.versions.rows) == 5


def test_a_material_that_disturbs_another_one_is_refused(site: SetupSite) -> None:
    c = site.administrator()
    setup = begin(c, "Solar glass sheet")
    ok = {"shape": "MIN", "unit": "mm", "limits": {"lower": "1"}, "limit_confirmed": True}
    items = [
        {"name_en": n, **ok} for n in ("Thickness", "Property", "SG-111AR", "Guaranteed value")
    ]
    body = {"name_en": "Solar glass", "name_zh": "", "items": items}
    assert c.put(f"{A}/setups/{setup}", json=body).status_code == 200
    assert error(c.post(f"{A}/setups/{setup}/start", json=WHO)) == (409, "setup_exists")
    c.put(f"{A}/setups/{setup}", json=body | {"name_en": "Glass SG-111AR"})
    assert c.post(f"{A}/setups/{setup}/check", json={}).json()["blocked"]
    assert error(c.post(f"{A}/setups/{setup}/start", json=WHO)) == (409, "setting_side_effect")


def test_files_go_to_the_ai_only_with_consent(site: SetupSite) -> None:
    c = site.administrator()
    setup = begin(c)
    assert error(add(c, setup, "a.exe", "COMPANY_SPEC", "x")) == (415, "unsupported_type")
    wrong = add(c, setup, "own.csv", "COMPANY_SPEC", COMPANY).json()["files"][0]["stored"]
    assert c.delete(f"{A}/setups/{setup}/files/{wrong}").json()["files"] == []
    add(c, setup, "own.csv", "COMPANY_SPEC", COMPANY)
    r = c.post(f"{A}/setups/{setup}/propose", json={})
    assert error(r) == (403, "ai_consent_required")
    site.model.fail = (500, "server_error")
    r = c.post(f"{A}/setups/{setup}/propose", json={"consent": True})
    assert error(r) == (502, "ai_failed")
    assert c.get(f"{A}/setups/{setup}").json()["items"] == []
    assert c.delete(f"{A}/setups/{setup}").json() == {"deleted": True}
    assert error(c.get(f"{A}/setups/{setup}")) == (404, "setup_not_found")


def test_every_setup_route_needs_the_password(site: SetupSite) -> None:
    c = site.visitor()
    x = "0" * 32
    for method, path, body in (
        ("GET", "/setups", None),
        ("POST", "/setups", {"name": "Backsheet"}),
        ("GET", f"/setups/{x}", None),
        ("DELETE", f"/setups/{x}", None),
        ("POST", f"/setups/{x}/propose", {}),
        ("PUT", f"/setups/{x}", {"items": []}),
        ("POST", f"/setups/{x}/check", {}),
        ("POST", f"/setups/{x}/start", WHO),
        ("GET", "/questions", None),
        ("POST", f"/questions/{x}", {"yes": True, "actor": "x"}),
    ):
        assert error(c.request(method, A + path, json=body)) == (403, "admin_locked"), path
    assert error(add(c, x, "a.csv", "COMPANY_SPEC", COMPANY)) == (403, "admin_locked")
