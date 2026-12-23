"""AI-assisted SPEC website: password, limits, suggestions a person accepts. Local fake model."""

from __future__ import annotations

import hashlib
import shutil
import threading
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fake_openai import Server
from fastapi.testclient import TestClient
from test_spec_web import CHOICE, Site, error, register, upload  # noqa: F401 - fixture

from msa_backend.spec_ai import MAY_BE_SENT, SCRYPT, AiService, AiSettings
from msa_backend.spec_web import create_app

PASSWORD = "only for this test"
TRANS = "GL.TRANSMITTANCE"
DOC = (
    b"Solar glass SG-111AR data sheet\n"
    b"We promise that every sheet has min. 93.6 % Solar transmittance.\n"
    b"On average a sheet has typically 2.0 mm Thickness.\n"
)


@pytest.fixture
def model() -> Iterator[Server]:
    s = Server()
    threading.Thread(target=s.serve_forever, args=(0.01,), daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


@pytest.fixture
def site(tmp_path: Path, register: Path) -> Site:  # noqa: F811
    return Site(tmp_path, register)


def switch_on(
    site: Site,
    model: Server,
    environ: dict[str, str] | None = None,
    replies: Path | None = None,
    **kw: Any,
) -> None:
    salt = b"0123456789abcdef"
    settings = AiSettings(
        enabled=True,
        password_salt_hex=salt.hex(),
        password_scrypt_hex=hashlib.scrypt(PASSWORD.encode(), salt=salt, **SCRYPT).hex(),
        ledger=site.root.parent / "ledger.sqlite3",
        api_url=model.url,
        **kw,
    )
    env = {"OPENAI_API_KEY": "not-a-key"} if environ is None else environ
    site.app = create_app(site.settings, site.clock, AiService(settings, site.clock, env, replies))


def unlock(c: TestClient, password: str = PASSWORD) -> Any:
    return c.post("/api/spec/ai/unlock", json={"password": password})


def confirmed(c: TestClient, doc: bytes = DOC) -> dict[str, Any]:
    case = upload(c, doc).json()
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    out: dict[str, Any] = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    return out


def url(case: dict[str, Any], more: str = "") -> str:
    return f"/api/spec/cases/{case['case_id']}/ai{more}"


def ask(c: TestClient, case: dict[str, Any]) -> Any:
    return c.post(url(case), json={"actor": "Lin", "expected_seq": case["seq"]})


def outcome(case: dict[str, Any], item: str = TRANS) -> str:
    return str(next(f["outcome"] for f in case["findings"] if f["ctq_id"] == item))


def test_from_password_to_a_decision_by_a_person(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    case = confirmed(c)
    assert outcome(case) == "UNKNOWN"
    assert error(c.get(url(case))) == (403, "ai_locked")
    assert error(ask(c, case)) == (403, "ai_locked")
    assert unlock(c).json()["unlocked"] is True

    plan = c.get(url(case)).json()
    assert (plan["calls"], plan["result"]) == (1, None)
    assert 0 < plan["max_usd"] < 0.03
    assert model.payloads == []  # looking is free

    result = ask(c, case).json()
    items = {i["ctq_id"]: i for i in result["items"]}
    assert items[TRANS]["result"] == "FILLED"
    assert items[TRANS]["value"].startswith("≥ 93.6")
    assert "93.6 %" in items[TRANS]["quote"]
    assert items["GL.THICKNESS"]["result"] == "REJECTED"  # a typical value is not a promise
    assert "value" not in items["GL.THICKNESS"]
    after = c.get(f"/api/spec/cases/{case['case_id']}").json()
    assert outcome(after) == "UNKNOWN"  # a suggestion alone changes nothing
    assert after["seq"] == case["seq"]

    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "checked"}
    done = c.post(url(case, "/accept"), json=body).json()
    assert outcome(done) == "PASS"
    review = done["reviews"][TRANS]
    assert (review["action"], review["actor"]) == ("CORRECT", "Lin")
    assert review["origin"]["kind"] == "AI_SUGGESTION"
    assert review["origin"]["reply_sha256"] == result["reply_sha256"]
    refused = c.post(url(case, "/accept"), json={**body, "ctq_id": "GL.THICKNESS"})
    assert error(refused) == (404, "ai_no_suggestion")


def test_a_warning_must_be_confirmed_by_name(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    line = (
        b"Example: 94 % is fine. We promise that every sheet has min. 93.6 % Solar transmittance.\n"
    )
    case = confirmed(c, b"Solar glass SG-111AR data sheet\n" + line)
    items = {i["ctq_id"]: i for i in ask(c, case).json()["items"]}
    item = items[TRANS]
    codes = [w["code"] for w in item["warnings"]]
    assert item["result"] == "WARNED" and codes
    assert item["value"].startswith("≥ 93.6")
    assert "93.6 %" in item["quote"]
    after = c.get(f"/api/spec/cases/{case['case_id']}").json()
    assert (outcome(after), after["seq"]) == ("UNKNOWN", case["seq"])

    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "read it"}
    for wrong in ([], ["NEGATED"], [*codes, "NEGATED"]):
        got = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": wrong})
        assert error(got) == (409, "ai_warnings_not_confirmed")
    done = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": codes}).json()
    assert outcome(done) == "PASS"
    assert done["reviews"][TRANS]["origin"]["confirmed_warnings"] == sorted(codes)


def test_what_leaves_the_service(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    ask(c, case)
    (sent,) = model.payloads
    text = str(sent)
    assert sent["store"] is False
    assert "93.6 %" in text  # the document text
    for private in ("Lin", "a.csv", "93.5", PASSWORD, site.root.name):  # 93.5: the buyer's limit
        assert private not in text


def test_the_same_question_is_paid_once(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    assert ask(c, case).json()["usd"] > 0
    assert c.get(url(case)).json()["calls"] == 0
    assert ask(c, case).json()["usd"] == 0
    assert len(model.payloads) == 1
    # Another material confirmation voids the old suggestions.
    again = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    c.post(f"/api/spec/cases/{case['case_id']}/material", json=again)
    assert c.get(url(case)).json()["result"] is None


def test_wrong_passwords_lock_the_visitor_and_then_everyone(site: Site, model: Server) -> None:
    switch_on(site, model, max_failures_all=7)
    a, b = site.visitor(), site.visitor()
    for _ in range(5):
        assert error(unlock(a, "wrong")) == (401, "ai_wrong_password")
    assert error(unlock(a)) == (423, "ai_blocked")
    assert unlock(b).json()["unlocked"] is True
    for _ in range(2):  # new cookies do not give new attempts without end
        unlock(site.visitor(), "wrong")
    assert error(unlock(site.visitor())) == (423, "ai_blocked")
    assert b.get("/api/spec/ai").json()["unlocked"] is True
    site.clock.now += 901
    assert unlock(a).json()["unlocked"] is True


def test_unlocking_ends(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    assert c.post("/api/spec/ai/lock").json()["unlocked"] is False
    unlock(c)
    site.clock.now += 3601
    assert c.get("/api/spec/ai").json()["unlocked"] is False
    assert (
        error(TestClient(site.app, base_url="https://site.example").get("/api/spec/ai"))[0] == 401
    )


def test_spending_limit(site: Site, model: Server) -> None:
    switch_on(site, model, visitor_daily_usd=Decimal("0.0001"))
    c = site.visitor()
    unlock(c)
    assert error(ask(c, confirmed(c))) == (429, "ai_budget")
    assert model.payloads == []


def test_failed_call_changes_nothing(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    model.fail = (400, "invalid_request")
    assert error(ask(c, case)) == (502, "ai_failed")
    assert c.get(url(case)).json()["result"] is None
    model.fail = (429, "project_spend_limit_exceeded")
    assert error(ask(c, case)) == (502, "ai_failed")
    assert c.get("/api/spec/ai").json()["available"] is False  # billing problem: switched off
    assert error(ask(c, case)) == (503, "ai_not_available")
    assert len(model.payloads) == 2


@pytest.mark.parametrize("missing", ["switch", "key"])
def test_off_unless_everything_is_set(site: Site, model: Server, missing: str) -> None:
    if missing == "key":
        switch_on(site, model, {})
    c = site.visitor()
    state = c.get("/api/spec/ai").json()
    assert (state["configured"], state["unlocked"]) == (False, False)
    assert error(unlock(c)) == (503, "ai_not_configured")
    assert error(ask(c, confirmed(c))) == (403, "ai_locked")


def test_a_document_of_unknown_origin_is_never_sent(site: Site, model: Server) -> None:
    """ADR-041: a visitor's upload is UNVERIFIED; that is no approval for an external call."""
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    assert MAY_BE_SENT == ("SYNTHETIC",)
    params = {"filename": "a.csv", "actor": "Lin", "data_origin": "PUBLIC_PROXY"}
    headers = {"content-type": "application/octet-stream"}
    case = c.post("/api/spec/cases", params=params, content=DOC, headers=headers).json()
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    plan = c.get(url(case)).json()
    assert (plan["not_sent"], plan["calls"]) == ("ORIGIN_NOT_APPROVED", 0)
    assert error(ask(c, case)) == (403, "ai_origin_not_approved")
    assert model.payloads == []


def test_replay_without_a_key(site: Site, model: Server, tmp_path: Path) -> None:
    """Stored replies of the samples are shown; anything else finds no provider."""
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    paid = ask(c, case).json()
    assert (paid["source"], len(model.payloads)) == ("CALL", 1)
    stored = next(site.root.glob("*/cases/*/replies"))
    shipped = tmp_path / "ai_replies"
    shutil.copytree(stored, shipped)

    switch_on(site, model, {}, shipped)
    c = site.visitor()
    state = unlock(c).json()
    assert (state["mode"], state["available"], state["unlocked"]) == ("replay", False, True)
    case = confirmed(c)
    assert c.get(url(case)).json()["calls"] == 0
    again = ask(c, case).json()
    assert (again["source"], again["usd"]) == ("STORE", 0)
    assert again["items"] == paid["items"]
    other = confirmed(c, DOC.replace(b"93.6", b"93.7"))
    assert c.get(url(other)).json()["calls"] == 1
    assert error(ask(c, other)) == (503, "ai_not_available")
    assert len(model.payloads) == 1


def test_kill_switch(site: Site, model: Server) -> None:
    switch_on(site, model, {"OPENAI_API_KEY": "not-a-key", "MSA_LLM_KILL_SWITCH": "1"})
    c = site.visitor()
    unlock(c)
    assert c.get("/api/spec/ai").json()["available"] is False
    assert error(ask(c, confirmed(c))) == (503, "ai_not_available")
    assert model.payloads == []
