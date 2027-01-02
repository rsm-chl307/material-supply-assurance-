"""The assistant on the simulated ERP: it finds facts, names their screen and changes nothing."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from llm_gateway import LLMGateway, PriceTable
from llm_gateway.budget import BudgetConfig
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import default_price_table_path
from llm_gateway.provider import (
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ResponseStatus,
    Usage,
)
from test_followup_erp import BASE, client_for, pipeline  # noqa: F401  (a fixture)

from msa_backend.followup.assistant_ai import AssistantAI, from_environment


class Model:
    """Gives prepared answers and remembers what it was sent."""

    def __init__(self, *answers: dict[str, Any] | str | Exception) -> None:
        self.answers = list(answers)
        self.sent: list[dict[str, Any]] = []

    def send(self, request: ProviderRequest) -> ProviderResponse:
        self.sent.append(dict(request.payload))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return ProviderResponse(ResponseStatus.COMPLETED, Usage(900, 200), text)


def use(
    client: TestClient,
    model: Model,
    folder: Path,
    environ: dict[str, str],
    budget_usd: Decimal = Decimal("0.05"),
) -> None:
    gateway = LLMGateway(
        model,
        SqliteLedger(folder / "ledger.sqlite3"),
        PriceTable.from_toml(default_price_table_path()),
        BudgetConfig(
            global_lifetime_usd=budget_usd,
            global_daily_usd=budget_usd,
            per_user_daily_usd=budget_usd,
            per_agent_daily_usd=budget_usd,
            per_request_max_usd=min(budget_usd, Decimal("0.005")),
            max_output_tokens_cap=1500,
            max_attempts=1,
        ),
        environ=environ,
    )
    state = cast(FastAPI, client.app).state
    state.assistant_ai = state.case_ai = AssistantAI(gateway)


@pytest.fixture
def client(tmp_path: Path, pipeline: None) -> TestClient:  # noqa: F811
    client = client_for(tmp_path / "data", erp=True)
    client.post(f"{BASE}/demo")
    return client


def ask(client: TestClient, question: str, **more: Any) -> dict[str, Any]:
    answer = client.post(f"{BASE}/assistant/ask", json={"question": question, **more})
    assert answer.status_code == 200, answer.text
    return cast(dict[str, Any], answer.json())


def form(query: str, name: str = "", topic: str = "NONE", screen: str = "NONE") -> dict[str, str]:
    return {"query": query, "name": name, "topic": topic, "screen": screen}


def test_questions_read_by_rules(client: TestClient) -> None:
    questions: list[tuple[str, str, str | None, str | None]] = [
        ("現在有哪些缺料要先處理", "SHORTAGES", "SHORTAGES", "chase"),
        ("定位膠帶為什麼會缺料", "MATERIAL", "STOP", "chase"),
        ("RM-1183 現在怎麼樣", "MATERIAL", "STOP", "chase"),
        ("哪些客戶訂單可能延遲", "ORDERS_AT_RISK", "ORDERS_AT_RISK", "meeting"),
        ("SO-00088 來得及嗎", "ORDER", "ORDER", "meeting"),
        ("還有哪些信沒處理", "WAITING_WORK", "WAITING_WORK", "replies"),
        ("組裝一線停機三天會怎樣", "OPEN_SCREEN", None, "trial"),
        ("安全庫存是什麼意思", "EXPLAIN", None, None),
        ("幫我下單", "CHANGE_REQUESTED", None, None),
        ("天氣如何", "OTHER", None, None),
    ]
    for question, query, first, page in questions:
        answer = ask(client, question)
        assert (answer["read_by"], answer["query"]) == ("RULES", query), question
        assert (answer["findings"][0]["code"] if answer["findings"] else None) == first, question
        assert (answer["screen"] or {}).get("page") == page, question


def test_the_facts_are_those_of_the_chase_list(client: TestClient) -> None:
    stop = ask(client, "定位膠帶")["findings"][0]["values"]
    items = client.get(f"{BASE}/chase").json()["items"]
    (item,) = [i for i in items if i["material_id"] == "RM-1183"]
    assert (stop["stop_date"], stop["missing"]) == (item["stop_date"], item["missing_total"])


def test_the_model_chooses_and_code_looks_up(client: TestClient, tmp_path: Path) -> None:
    model = Model(
        form("MATERIAL", "膠帶"),
        form("MATERIAL", "不存在的料"),
        form("MATERIAL"),
        form("DROP_TABLES"),
        "no form",
        ProviderError("server_error", 500),
    )
    use(client, model, tmp_path, {})
    assert client.get(f"{BASE}/assistant").json() == {"ai": True}
    found = ask(client, "那個膠帶還撐得住嗎")
    assert (found["read_by"] == "AI" and found["candidates"] == []) or len(found["candidates"]) > 1
    unknown = ask(client, "不存在的料怎麼了")
    assert unknown["findings"] == [] and unknown["candidates"] == []
    # "it" is the material that is open on the page.
    assert ask(client, "它什麼時候缺", material_id="RM-1183")["findings"][0]["code"] == "STOP"
    assert ask(client, "x")["query"] == "OTHER"  # not one of the queries
    # No usable answer: the rules go on.
    assert ask(client, "有哪些缺料")["read_by"] == "RULES"
    assert ask(client, "有哪些缺料")["query"] == "SHORTAGES"
    # The model got the question, and nothing of the company data.
    assert "定位膠帶" not in json.dumps(model.sent[0], ensure_ascii=False)


def test_the_kill_switch_leaves_the_rules(client: TestClient, tmp_path: Path) -> None:
    model = Model()
    use(client, model, tmp_path, {"MSA_LLM_KILL_SWITCH": "1"})
    assert client.get(f"{BASE}/assistant").json() == {"ai": False}
    assert ask(client, "有哪些缺料")["read_by"] == "RULES" and model.sent == []
    assert from_environment({"OPENAI_API_KEY": "x"}, tmp_path) is None  # not switched on


def test_spent_budget_uses_keywords_without_calling_model(
    client: TestClient, tmp_path: Path
) -> None:
    model = Model(form("SHORTAGES"))
    use(client, model, tmp_path, {}, budget_usd=Decimal("0.000001"))
    assert ask(client, "有哪些缺料")["read_by"] == "RULES"
    assert model.sent == []


def case_of(client: TestClient, material_id: str) -> dict[str, Any]:
    answer = client.post(f"{BASE}/assistant/case", json={"material_id": material_id})
    assert answer.status_code == 200, answer.text
    return cast(dict[str, Any], answer.json())


def test_a_case_without_a_model(client: TestClient) -> None:
    # The goods are here and wait for quality: no supplier is looked at.
    inspected = case_of(client, "RM-1183")
    assert inspected["chosen_by"] == "RULES" and inspected["looks"] == ["DOCUMENTS", "CUSTOMERS"]
    codes = {f["id"]: f["code"] for f in inspected["findings"]}
    expected = ["STOP", "IN_INSPECTION", "ADVICE", "ORDERS_AT_RISK"]
    assert [codes[i] for i in inspected["important"]] == expected
    ordered = case_of(client, "RM-1316")
    assert ordered["looks"][0].startswith("SUPPLIER ") and "CUSTOMERS" in ordered["looks"]
    assert client.post(f"{BASE}/assistant/case", json={"material_id": "RM-X"}).status_code == 404


def test_a_case_with_a_model_stays_within_its_limits(client: TestClient, tmp_path: Path) -> None:
    before = client.get(f"{BASE}/chase").json()
    model = Model(
        {"next": "CUSTOMERS", "important": []},
        {"next": "FINISH", "important": ["F1", "F99", "F1"]},
    )
    use(client, model, tmp_path, {})
    case = case_of(client, "RM-1316")
    assert (case["chosen_by"], case["looks"]) == ("AI", ["CUSTOMERS"])
    assert case["important"] == ["F1"]  # an id that does not exist is dropped

    # A look that is not offered: the fixed order takes over and the model is not asked again.
    model = Model({"next": "SEND_MAIL", "important": []})
    use(client, model, tmp_path, {})
    case = case_of(client, "RM-1316")
    assert case["chosen_by"] == "RULES" and len(model.sent) == 1

    # A model that never finishes is stopped.
    def next_look(request: ProviderRequest) -> ProviderResponse:
        schema = request.payload["text"]["format"]["schema"]
        answer = {"next": schema["properties"]["next"]["enum"][0], "important": []}
        return ProviderResponse(ResponseStatus.COMPLETED, Usage(1, 1), json.dumps(answer))

    endless = Model()
    endless.send = next_look  # type: ignore[method-assign]
    use(client, endless, tmp_path, {})
    assert len(case_of(client, "RM-1316")["looks"]) <= 6
    assert client.get(f"{BASE}/chase").json() | {"generated_at": 0} == before | {"generated_at": 0}


def test_names_are_found_as_people_write_them(client: TestClient) -> None:
    """矽膠B款 must not be taken for 矽膠, which is another material and not short."""
    for question in ("矽膠B款撐得到月底嗎", "矽膠 B款", "rm-1316"):
        stop = ask(client, question)["findings"][0]
        assert (stop["code"], stop["values"]["name"]) == ("STOP", "矽膠 B款"), question


def test_the_shown_day_is_the_day_of_the_answer(client: TestClient) -> None:
    for day in ("2027-01-08", "2027-01-14"):
        items = client.get(f"{BASE}/chase?day={day}").json()["items"]
        item = next(i for i in items if i["stop_date"])
        answer = client.post(
            f"{BASE}/assistant/case", json={"material_id": item["material_id"], "day": day}
        ).json()
        assert answer["as_of"] == day
        assert answer["findings"][0]["values"]["stop_date"] == item["stop_date"]
        asked = ask(client, item["material_id"], day=day)["findings"][0]
        assert asked["values"]["stop_date"] == item["stop_date"]
