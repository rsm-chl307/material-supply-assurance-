"""AI-assisted SPEC website: password, limits, suggestions a person accepts. Local fake model."""

from __future__ import annotations

import hashlib
import json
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

from msa_backend.spec_ai import MAY_BE_SENT, AiService, AiSettings
from msa_backend.spec_password import SCRYPT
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


def ask(c: TestClient, case: dict[str, Any], consent: bool = True, again: bool = False) -> Any:
    body = {"actor": "Lin", "expected_seq": case["seq"], "consent": consent, "again": again}
    return c.post(url(case), json=body)


def own_sample(site: Site, doc: bytes = DOC) -> None:
    """Ship ``doc`` as the sample "glass"; call before ``switch_on``."""
    folder = site.settings.samples_dir
    assert folder is not None
    (folder / "glass.csv").write_bytes(doc)
    entry = {"id": "glass", "file": "glass.csv", "choice": CHOICE}
    entry["sha256"] = hashlib.sha256(doc).hexdigest()
    (folder / "samples.json").write_text(json.dumps({"samples": [entry]}))


def sample(c: TestClient) -> dict[str, Any]:
    case = c.post("/api/spec/samples/glass", params={"actor": "Lin"}).json()
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    out: dict[str, Any] = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    return out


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
    typical = items["GL.THICKNESS"]  # shown as a reference value, never offered as a promise
    assert (typical["result"], typical["may_be_spec"]) == ("REFERENCE", False)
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
    assert error(refused) == (409, "ai_basis_required")
    refused = c.post(url(case, "/accept"), json={**body, "ctq_id": "GL.HAZE"})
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


def test_a_person_says_what_a_bare_number_is_worth(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    doc = (
        b"Solar glass SG-111AR data sheet\n"
        b"Every sheet has 94.6 % Solar transmittance.\n"
        b"Every sheet has 2.0 mm Thickness.\n"
    )
    case = confirmed(c, doc)
    items = {i["ctq_id"]: i for i in ask(c, case).json()["items"]}
    trans, thick = items[TRANS], items["GL.THICKNESS"]
    assert (trans["result"], trans["may_be_spec"]) == ("BASIS_OPEN", True)
    assert trans["value"].startswith("94.6") and "94.6 %" in trans["quote"]
    # two-sided requirement and no tolerance: the number can only be a reference value
    assert (thick["result"], thick["may_be_spec"]) == ("BASIS_OPEN", False)
    after = c.get(f"/api/spec/cases/{case['case_id']}").json()
    assert (outcome(after), after["seq"]) == ("UNKNOWN", case["seq"])

    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "read it"}
    codes = [w["code"] for w in trans["warnings"]]
    body["confirmed_warnings"] = codes
    assert error(c.post(url(case, "/accept"), json=body)) == (409, "ai_basis_required")
    spec = {**body, "basis": "SUPPLIER_SPEC"}
    wrong = {**spec, "ctq_id": "GL.THICKNESS"}
    assert error(c.post(url(case, "/accept"), json=wrong)) == (409, "ai_basis_required")
    # the plain review route cannot make this declaration
    plain = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "action": "CORRECT"}
    plain |= {"reason": "x", "value": trans["value"], "page": trans["page"], "cell": trans["cell"]}
    route = f"/api/spec/cases/{case['case_id']}/reviews"
    assert error(c.post(route, json=plain)) == (422, "point_is_not_a_guarantee")
    assert c.post(route, json={**plain, "supplier_spec": True}).status_code == 422

    done = c.post(url(case, "/accept"), json=spec).json()
    assert outcome(done) == "PASS"
    origin = done["reviews"][TRANS]["origin"]
    assert (origin["basis"], origin["shown_value"]) == ("SUPPLIER_SPEC", trans["value"])


def test_a_reference_value_is_recorded_but_never_decides(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    line = b"On average a sheet has typically 94.6 % Solar transmittance.\n"
    case = confirmed(c, b"Solar glass SG-111AR data sheet\n" + line)
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == TRANS)
    assert (item["result"], item["may_be_spec"]) == ("REFERENCE", False)
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "typical"}
    refused = c.post(url(case, "/accept"), json={**body, "basis": "SUPPLIER_SPEC"})
    assert error(refused) == (409, "ai_basis_required")
    done = c.post(url(case, "/accept"), json={**body, "basis": "REFERENCE"}).json()
    assert outcome(done) not in ("PASS", "FAIL")
    review = done["reviews"][TRANS]
    assert (review["action"], review.get("value")) == ("ASK_SUPPLIER", None)
    assert review["origin"]["basis"] == "REFERENCE"
    assert review["origin"]["shown_value"] == item["value"]


def test_an_unusual_number_counts_only_after_its_warning(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    line = b"We promise that every sheet has min. 9.36 % Solar transmittance.\n"
    case = confirmed(c, b"Solar glass SG-111AR data sheet\n" + line)
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == TRANS)
    codes = [w["code"] for w in item["warnings"]]
    assert item["result"] == "WARNED" and codes[0] == "IMPLAUSIBLE_VALUE"
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "read it"}
    got = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": codes[1:]})
    assert error(got) == (409, "ai_warnings_not_confirmed")
    done = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": codes}).json()
    # Taken over as read. A promised minimum below the requirement stays with a person.
    found = next(f for f in done["findings"] if f["ctq_id"] == TRANS)
    assert found["reason"] == "PARTIAL_OVERLAP"
    assert done["reviews"][TRANS]["implausible_confirmed"] is True


def test_a_person_decides_about_a_promise_below_the_requirement(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    line = b"We promise that every sheet has min. 91 % Solar transmittance.\n"

    def start() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        case = confirmed(c, b"Solar glass SG-111AR data sheet\n" + line)
        item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == TRANS)
        body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "too low"}
        return case, item, body | {"confirmed_warnings": [w["code"] for w in item["warnings"]]}

    case, item, body = start()
    # What the rules would say is known before, the same after a reload, and nothing is stored.
    preview = {"outcome": "NEEDS_REVIEW", "reason": "PARTIAL_OVERLAP"}
    assert item["preview"] == preview
    again = c.get(url(case)).json()["result"]["items"]
    assert next(i for i in again if i["ctq_id"] == TRANS)["preview"] == preview
    assert c.get(f"/api/spec/cases/{case['case_id']}").json()["seq"] == case["seq"]
    done = c.post(url(case, "/accept"), json={**body, "decision": "NOT_MET"}).json()
    assert outcome(done) == done["outcome"] == "FAIL"
    review = done["reviews"][TRANS]
    assert (review["action"], review["meets"]) == ("CORRECT", False)
    assert review["value"] == item["value"] and review["origin"]["kind"] == "AI_SUGGESTION"

    case, item, body = start()
    done = c.post(url(case, "/accept"), json={**body, "decision": "MET"}).json()
    found = next(f for f in done["findings"] if f["ctq_id"] == TRANS)
    assert (found["outcome"], found["reason"]) == ("PASS", "JUDGED_MET")
    assert done["reviews"][TRANS]["meets"] is True and done["outcome"] == "NEEDS_REVIEW"

    case, item, body = start()
    done = c.post(url(case, "/accept"), json={**body, "decision": "ASK_SUPPLIER"}).json()
    assert outcome(done) not in ("PASS", "FAIL")
    review = done["reviews"][TRANS]
    assert (review["action"], review.get("value")) == ("ASK_SUPPLIER", None)
    assert review["origin"]["shown_value"] == item["value"]  # what was seen is not lost
    assert "basis" not in review["origin"]


def test_a_person_cannot_judge_a_value_the_rules_accept(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    items = {i["ctq_id"]: i for i in ask(c, case).json()["items"]}
    assert items[TRANS]["preview"] == {"outcome": "PASS", "reason": "WITHIN_LIMITS"}
    assert "preview" not in items["GL.THICKNESS"]  # a reference value decides nothing
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "x"}
    for decision in ("MET", "NOT_MET"):
        got = c.post(url(case, "/accept"), json={**body, "decision": decision})
        assert error(got) == (422, "judgement_not_allowed")
        typical = {**body, "ctq_id": "GL.THICKNESS", "basis": "REFERENCE", "decision": decision}
        got = c.post(url(case, "/accept"), json=typical)
        assert error(got) == (409, "ai_decision_not_allowed")
    assert c.get(f"/api/spec/cases/{case['case_id']}").json()["seq"] == case["seq"]


def test_text_without_a_value_is_shown_but_cannot_be_taken_over(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    line = b"We promise that every sheet has min. 93.6 %/K Solar transmittance.\n"
    case = confirmed(c, b"Solar glass SG-111AR data sheet\n" + line)
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == TRANS)
    assert item["result"] == "AS_WRITTEN" and "value" not in item
    assert "93.6 %" in item["said"] and "Solar transmittance" in item["quote"]
    assert item["page"] is not None or item["cell"] is not None
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "read it"}
    assert error(c.post(url(case, "/accept"), json=body)) == (404, "ai_no_suggestion")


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


def test_an_upload_is_sent_only_after_the_visitor_agreed(site: Site, model: Server) -> None:
    """ADR-043. The service itself refuses; a declared origin or the page cannot replace it."""
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    for origin in (None, "SYNTHETIC", "PUBLIC_PROXY"):
        case = upload(c, DOC, origin=origin).json()
        body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
        case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
        plan = c.get(url(case)).json()
        assert (plan["not_sent"], plan["calls"], plan["consent_required"]) == (None, 1, True)
        assert error(ask(c, case, consent=False)) == (403, "ai_consent_required")
        assert error(c.post(url(case), json={"actor": "Lin", "expected_seq": case["seq"]})) == (
            403,
            "ai_consent_required",
        )
    assert model.payloads == []
    result = ask(c, case).json()
    assert result["consent"]["actor"] == "Lin"
    assert len(model.payloads) == 1
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "checked"}
    done = c.post(url(case, "/accept"), json=body).json()
    assert done["reviews"][TRANS]["origin"]["consent"] == result["consent"]


def test_a_document_declared_as_real_data_is_never_sent(site: Site, model: Server) -> None:
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    assert "REAL_OBSERVED" not in MAY_BE_SENT
    case = upload(c, DOC, origin="REAL_OBSERVED").json()
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    plan = c.get(url(case)).json()
    assert (plan["not_sent"], plan["calls"]) == ("ORIGIN_NOT_APPROVED", 0)
    assert error(ask(c, case)) == (403, "ai_origin_not_approved")
    assert model.payloads == []


def test_a_sample_is_asked_live_and_the_stored_reply_is_the_way_out(
    site: Site, model: Server, tmp_path: Path
) -> None:
    own_sample(site)
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    assert ask(c, sample(c), consent=False).json()["source"] == "CALL"  # no consent needed
    shipped = tmp_path / "ai_replies"
    shutil.copytree(next(site.root.glob("*/cases/*/replies")), shipped)

    switch_on(site, model, replies=shipped)
    c = site.visitor()
    unlock(c)
    case = sample(c)
    plan = c.get(url(case)).json()
    assert (plan["calls"], plan["stored_sample"], plan["consent_required"]) == (1, True, False)
    live = ask(c, case, consent=False).json()
    assert (live["source"], live["stored_because"]) == ("CALL", None)
    assert live["usd"] > 0
    assert len(model.payloads) == 2

    model.fail = (400, "invalid_request")
    case = sample(c)
    stored = ask(c, case, consent=False).json()
    assert (stored["source"], stored["usd"]) == ("STORE", 0)
    assert stored["stored_because"].startswith("CALL_FAILED")
    assert stored["items"] == live["items"]
    # A visitor's own document never gets the stored reply of a sample.
    assert error(ask(c, confirmed(c))) == (502, "ai_failed")


def test_answers_without_values_are_asked_once_more(
    site: Site, model: Server, tmp_path: Path
) -> None:
    own_sample(site)
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    one = ask(c, sample(c)).json()
    shipped = tmp_path / "ai_replies"
    shutil.copytree(next(site.root.glob("*/cases/*/replies")), shipped)
    switch_on(site, model, replies=shipped)
    c = site.visitor()
    unlock(c)

    model.payloads.clear()
    model.blank = 1
    case = confirmed(c)
    again = ask(c, case).json()
    assert (len(model.payloads), again["stored_because"]) == (2, None)
    assert again["usd"] == pytest.approx(2 * one["usd"])  # both calls are shown
    assert again["usd"] <= c.get(url(confirmed(c, DOC + b"x\n"))).json()["max_usd"]
    assert {i["ctq_id"]: i for i in again["items"]}[TRANS]["result"] == "FILLED"

    model.payloads.clear()
    model.blank = 99  # never more than two calls
    own = ask(c, confirmed(c)).json()
    assert {i["ctq_id"]: i for i in own["items"]}[TRANS]["check"] == "ANSWER_INCOMPLETE"
    assert (len(model.payloads), own["stored_because"]) == (2, None)
    shown = ask(c, sample(c)).json()
    assert (shown["source"], shown["stored_because"]) == ("STORE", "NO_USABLE_ANSWER")
    assert (shown["usd"] > 0, len(model.payloads)) == (True, 4)
    assert shown["items"] == one["items"]


def test_a_document_that_costs_too_much_is_not_offered(site: Site, model: Server) -> None:
    switch_on(site, model, visitor_daily_usd=Decimal("0.0001"))
    c = site.visitor()
    unlock(c)
    plan = c.get(url(confirmed(c))).json()
    assert (plan["not_sent"], plan["calls"], plan["max_usd"]) == ("TOO_LONG", 0, 0)


def test_live_on_cloud_run_needs_the_durable_ledger(tmp_path: Path) -> None:
    cloud = {"K_SERVICE": "spec-web", "OPENAI_API_KEY": "not-a-key"}
    on: dict[str, Any] = {"enabled": True, "password_salt_hex": "00", "password_scrypt_hex": "00"}
    with pytest.raises(ValueError, match="durable"):
        AiService(AiSettings(**on, ledger=tmp_path / "x.sqlite3"), environ=cloud)
    name = "gs://bucket/spec-ai/ledger.sqlite3"
    service = AiService(AiSettings(**on, ledger_object=name), environ=cloud)
    # No metadata server here: the ledger cannot be read, so the AI is off.
    assert service.gateway is not None and service.gateway.kill_switch_active()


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


def test_the_first_design_can_be_asked_again(site: Site, model: Server) -> None:
    """Certificates are still read with the first design."""
    switch_on(site, model)
    c = site.visitor()
    unlock(c)
    case = confirmed(c)
    first = ask(c, case).json()
    case = c.get(f"/api/spec/cases/{case['case_id']}").json()
    second = ask(c, case, consent=False, again=True).json()
    assert (first["runs"], second["runs"], len(model.payloads)) == (1, 2, 2)
    assert second["items"] == first["items"] and second["usd"] > 0
    model.fail = (500, "server_error")
    assert error(ask(c, case, consent=False, again=True)) == (502, "ai_again_failed")
    assert c.get(url(case)).json()["result"]["runs"] == 2
