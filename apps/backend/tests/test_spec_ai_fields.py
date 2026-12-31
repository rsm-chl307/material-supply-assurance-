"""Second design of the AI version on the website (ADR-058, ADR-061): the model reads every item,
and a person chooses where the rules and the model differ. Local fake model."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fake_openai import Server
from test_spec_ai import ask, model, outcome, own_sample, sample, switch_on, unlock, url
from test_spec_web import CHOICE, Site, error, register, upload

from msa_backend.spec_web import load_samples

__all__ = ["model", "register"]  # fixtures

THICK, TRANS, HAZE = "GL.THICKNESS", "GL.TRANSMITTANCE", "GL.HAZE"
DOC = (
    "Solar glass SG-111AR\n"
    "Property,Unit,Guaranteed value\n"
    "Thickness,mm,2.0 ± 0.10\n"
    "Edge band,mm,3.2 ± 0.20\n"
    "Lichtdurchlass,%,min. 94.6\n"
).encode()
SAME = {
    "row": "2.0 ± 0.10",
    "kind": "NOMINAL_TOLERANCE",
    "values": [{"text": "2.0", "column": 3}, {"text": "0.10", "column": 3}],
    "name_text": "Thickness",
    "unit_text": "mm",
}
OTHER = SAME | {
    "row": "3.2 ± 0.20",
    "values": [{"text": "3.2", "column": 3}, {"text": "0.20", "column": 3}],
}
GERMAN = {
    "row": "Lichtdurchlass",
    "kind": "MIN",
    "values": [{"text": "94.6", "column": 3}],
    "name_text": "Lichtdurchlass",
    "limit_text": "min.",
    "unit_text": "%",
}


@pytest.fixture
def site(tmp_path: Path, register: Path) -> Iterator[Site]:
    yield Site(tmp_path, register)


def opened(site: Site, model: Server, says: dict[str, Any], doc: bytes = DOC) -> Any:
    model.says = says
    switch_on(site, model, design="fields")
    c = site.visitor()
    assert unlock(c).json()["design"] == "fields"
    case = upload(c, doc).json()
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    return c, case


def again(c: Any, case: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = c.get(f"/api/spec/cases/{case['case_id']}").json()
    return out


def test_two_readings_withdraw_the_result_until_a_person_chooses(
    site: Site,
    model: Server,
) -> None:
    c, case = opened(site, model, {THICK: OTHER})
    assert outcome(case, THICK) == "PASS"  # the rules alone
    result = ask(c, case).json()
    item = next(i for i in result["items"] if i["ctq_id"] == THICK)
    assert (result["design"], item["result"]) == ("fields", "TWO_VALUES")
    assert [(r["by"], r["value"].split()[0]) for r in item["readings"]] == [
        ("RULES", "2"),
        ("AI", "3.2"),
    ]
    assert "2.0" in item["readings"][0]["quote"] and "3.2" in item["readings"][1]["quote"]
    assert all(r["page"] or r["cell"] for r in item["readings"])

    after = again(c, case)
    assert after["seq"] == result["seq"] == case["seq"] + 1
    assert outcome(after, THICK) == "NEEDS_REVIEW" and THICK in after["open_items"]
    events = c.get(f"/api/spec/cases/{case['case_id']}/events").json()
    assert (events[-1]["type"], events[-1]["data"]["doubted"]) == ("SECOND_READING", [THICK])
    signed = {"actor": "Wu", "expected_seq": after["seq"]}
    route = f"/api/spec/cases/{case['case_id']}/sign-off"
    assert error(c.post(route, json=signed)) == (409, "open_items")
    # Nobody can simply confirm the withdrawn reading.
    plain = {"actor": "Lin", "expected_seq": after["seq"], "ctq_id": THICK, "action": "CONFIRM"}
    route = f"/api/spec/cases/{case['case_id']}/reviews"
    assert error(c.post(route, json={**plain, "reason": "x"})) == (422, "action_not_allowed")
    # Asking again changes nothing more.
    assert ask(c, after).json()["seq"] == after["seq"]

    body = {"actor": "Lin", "expected_seq": after["seq"], "ctq_id": THICK, "reason": "read it"}
    assert error(c.post(url(case, "/accept"), json=body)) == (409, "ai_reading_required")
    by_ai = item["readings"][1]
    codes = [w["code"] for w in by_ai["warnings"]]
    ai = {**body, "reading": "AI"}
    if codes:
        assert error(c.post(url(case, "/accept"), json=ai)) == (409, "ai_warnings_not_confirmed")
    done = c.post(url(case, "/accept"), json={**body, "reading": "RULES"}).json()
    assert outcome(done, THICK) == "PASS"
    assert done["reviews"][THICK]["origin"]["kind"] == "RULES_READING"
    ai |= {"expected_seq": done["seq"], "confirmed_warnings": codes}
    done = c.post(url(case, "/accept"), json=ai).json()  # a later decision replaces the first
    assert outcome(done, THICK) != "PASS"
    assert done["reviews"][THICK]["origin"]["kind"] == "AI_SUGGESTION"


def test_the_same_reading_twice_stays_as_it_is(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: SAME})
    plan = c.get(url(case)).json()
    assert plan["calls"] == 1 and plan["open_items"] > 1  # also what the rules have read
    result = ask(c, case).json()
    item = next(i for i in result["items"] if i["ctq_id"] == THICK)
    assert (item["result"], item.get("value"), item["name"]) == ("AGREED", None, "Thickness")
    after = again(c, case)
    assert (after["seq"], outcome(after, THICK)) == (case["seq"], "PASS")


def test_a_value_only_the_rules_read_needs_a_person(site: Site, model: Server) -> None:
    c, case = opened(site, model, {})
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == THICK)
    assert (item["result"], item["by"], item["warnings"]) == ("CHECKED", "RULES", [])
    after = again(c, case)
    assert outcome(after, THICK) == "NEEDS_REVIEW"
    body = {"actor": "Lin", "expected_seq": after["seq"], "ctq_id": THICK, "reason": "read it"}
    done = c.post(url(case, "/accept"), json=body).json()
    assert outcome(done, THICK) == "PASS"
    assert done["reviews"][THICK]["origin"]["kind"] == "RULES_READING"


def test_the_name_in_the_document_is_shown_and_confirmed(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: SAME, TRANS: GERMAN})
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == TRANS)
    codes = [w["code"] for w in item["warnings"]]
    assert item["name"] == "Lichtdurchlass" and "NAME_BY_MODEL" in codes
    assert not {"RULES_NOT_READ", "RULES_ONLY"} & set(codes)  # nothing a person could check
    assert "level" not in json.dumps(item) and "alarm" not in json.dumps(item)
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": TRANS, "reason": "read it"}
    got = c.post(url(case, "/accept"), json=body)
    assert error(got) == (409, "ai_warnings_not_confirmed")
    done = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": codes}).json()
    assert outcome(done) == "PASS"


def test_an_item_a_person_has_judged_is_not_withdrawn(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: OTHER})
    body = {"actor": "Lin", "expected_seq": case["seq"], "ctq_id": THICK, "action": "CONFIRM"}
    route = f"/api/spec/cases/{case['case_id']}/reviews"
    case = c.post(route, json={**body, "reason": "read it"}).json()
    ask(c, case)
    assert (again(c, case)["seq"], outcome(again(c, case), THICK)) == (case["seq"], "PASS")


def test_the_material_confirmed_again_brings_the_rules_back(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: OTHER})
    seq = ask(c, case).json()["seq"]
    body = {"actor": "Lin", "expected_seq": seq, **CHOICE}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    assert outcome(case, THICK) == "PASS"
    assert c.get(url(case)).json()["result"] is None


def test_stored_replies_without_a_key(site: Site, model: Server, tmp_path: Path) -> None:
    own_sample(site, DOC)
    model.says = {THICK: SAME, TRANS: GERMAN}
    switch_on(site, model, design="fields")
    c = site.visitor()
    unlock(c)
    paid = ask(c, sample(c)).json()
    shipped = tmp_path / "ai_replies"
    shutil.copytree(next(site.root.glob("*/cases/*/replies")), shipped)
    switch_on(site, model, {}, shipped, design="fields")
    c = site.visitor()
    unlock(c)
    case = sample(c)
    assert c.get(url(case)).json()["calls"] == 0
    stored = ask(c, case).json()
    assert (stored["source"], stored["usd"], stored["items"]) == ("STORE", 0, paid["items"])
    # The replies of one design are not taken for the other one.
    switch_on(site, model, {}, shipped)
    c = site.visitor()
    unlock(c)
    assert c.get(url(sample(c))).json()["calls"] == 1
    assert len(model.payloads) == 1


def test_documents_of_others_are_never_samples_on_the_website(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = site.settings.samples_dir
    assert folder is not None
    info = json.loads((folder / "samples.json").read_text())
    info["samples"][0]["origin"] = "PUBLIC_PROXY"
    (folder / "samples.json").write_text(json.dumps(info))
    assert load_samples(folder)["glass"].origin == "PUBLIC_PROXY"
    monkeypatch.setenv("K_SERVICE", "spec-web")
    with pytest.raises(ValueError, match="SYNTHETIC"):
        load_samples(folder)


def test_asking_again_replaces_the_answer_but_not_a_decision(site: Site, model: Server) -> None:
    """The first answer missed the thickness; the second reads it like the rules."""
    c, case = opened(site, model, {TRANS: GERMAN})
    first = ask(c, case).json()
    assert first["runs"] == 1 and first["again"]["consent_required"] is False
    assert first["again"]["max_usd"] > 0
    now = again(c, case)
    assert outcome(now, THICK) == "NEEDS_REVIEW"
    item = next(i for i in first["items"] if i["ctq_id"] == TRANS)
    body = {"actor": "Lin", "expected_seq": now["seq"], "ctq_id": TRANS, "reason": "read it"}
    codes = [w["code"] for w in item["warnings"]]
    now = c.post(url(case, "/accept"), json={**body, "confirmed_warnings": codes}).json()

    model.says = {THICK: SAME}  # and the decided item is no longer found
    second = ask(c, now, consent=False, again=True).json()  # agreed for this document already
    assert len(model.payloads) == 2 and second["usd"] > 0 and second["runs"] == 2
    assert second["consent"] == first["consent"]
    items = {i["ctq_id"]: i for i in second["items"]}
    assert items[THICK]["result"] == "AGREED"
    assert items[TRANS]["value"] == item["value"]  # what the person decided with
    now = again(c, case)
    assert outcome(now, THICK) == "PASS" and outcome(now, TRANS) == "PASS"
    # Without "again" the newest answer is shown, free.
    assert ask(c, now, consent=False).json()["usd"] == 0 and len(model.payloads) == 2


def test_a_failed_second_reading_leaves_the_first(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: SAME, TRANS: GERMAN})
    first = ask(c, case).json()
    model.fail = (500, "server_error")
    assert error(ask(c, case, again=True)) == (502, "ai_again_failed")
    kept = c.get(url(case)).json()["result"]
    assert kept["items"] == first["items"] and kept["runs"] == 1
    assert again(c, case)["seq"] == case["seq"]


def test_a_stored_answer_needs_no_new_agreement(site: Site, model: Server) -> None:
    """After the material was confirmed again nothing is sent, so nothing has to be agreed."""
    c, case = opened(site, model, {THICK: SAME})
    ask(c, case)
    body = {"actor": "Lin", "expected_seq": case["seq"], **CHOICE}
    case = c.post(f"/api/spec/cases/{case['case_id']}/material", json=body).json()
    plan = c.get(url(case)).json()
    assert (plan["calls"], plan["consent_required"], plan["result"]) == (0, False, None)
    got = ask(c, case, consent=False)
    assert got.status_code == 200 and got.json()["usd"] == 0 and len(model.payloads) == 1


def test_a_new_document_still_needs_the_agreement(site: Site, model: Server) -> None:
    c, case = opened(site, model, {THICK: SAME})
    assert error(ask(c, case, consent=False)) == (403, "ai_consent_required")
    assert error(ask(c, case, consent=False, again=True)) == (403, "ai_consent_required")
    assert model.payloads == []


def test_a_tolerance_with_two_sides_is_judged(site: Site, model: Server) -> None:
    says = {
        "row": "2.0 -0.05/+0.15",
        "kind": "NOMINAL_TOLERANCE",
        "values": [{"text": x, "column": 3} for x in ("2.0", "0.05", "0.15")],
        "name_text": "Thickness",
        "unit_text": "mm",
    }
    doc = DOC.replace("2.0 ± 0.10".encode(), b"2.0 -0.05/+0.15")
    c, case = opened(site, model, {THICK: says}, doc)
    item = next(i for i in ask(c, case).json()["items"] if i["ctq_id"] == THICK)
    assert item["result"] == "AGREED"
    found = next(f for f in again(c, case)["findings"] if f["ctq_id"] == THICK)
    assert (found["extraction"]["value"]["tol_minus"], found["outcome"]) == ("0.05", "PASS")
