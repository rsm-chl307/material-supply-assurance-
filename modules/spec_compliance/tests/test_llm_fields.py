"""Second design of the AI version (ADR-058), offline. SYNTHETIC rows, scripted replies.

A wrong value without a warning is the worst error, so most tests try to get one through.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from llm_gateway import BudgetConfig, LLMGateway, PriceTable, SqliteLedger
from llm_gateway.pricing import default_price_table_path
from llm_gateway.provider import ProviderRequest, ProviderResponse, ResponseStatus, Usage
from spec_compliance.assessment.products import extract_own
from spec_compliance.llm_fallback import (
    Job,
    ModelConfig,
    ReplyStore,
    dry_run,
    dry_run_combined,
)
from spec_compliance.llm_fallback.checks import WARNINGS
from spec_compliance.llm_fallback.combined import CombinedResult, prepare, run_combined
from spec_compliance.llm_fallback.fields_checks import (
    NEW_WARNINGS,
    NOTES,
    is_alarm,
    rules_doubt,
)
from spec_compliance.llm_fallback.fields_request import (
    COVERS,
    EARLIER_VERSIONS,
    KINDS,
    MEANINGS,
    SCHEMA,
    VERSION,
    WORTHS,
    FieldAnswer,
    FieldReply,
    Statement,
    Written,
    build,
    parse,
)
from spec_compliance.llm_fallback.unit_choices import (
    SCALE,
    choices,
    conversion_of,
    convert,
    number,
    offered,
)
from spec_compliance.v3.explained import other_form_of_iron
from spec_compliance.v3.extract import Extraction, Query
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import CtqSpec
from spec_compliance.v3.values import UNIT_FORMS

PRODUCT = "SG-221AR"
TRANS, STRESS = "GL.TRANSMITTANCE", "GL.SURFACE_STRESS"
Answer = dict[str, Any]


class Model:
    def __init__(self, reply: str) -> None:
        self.reply, self.calls = reply, list[ProviderRequest]()

    def send(self, request: ProviderRequest) -> ProviderResponse:
        self.calls.append(request)
        return ProviderResponse(ResponseStatus.COMPLETED, Usage(1000, 200), self.reply)


@pytest.fixture(scope="module")
def register() -> Path:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        return Path(p)


def table(*rows: list[str], above: tuple[str, ...] = ()) -> Document:
    out = [Row(i, [t], "text", 1) for i, t in enumerate((PRODUCT, *above))]
    for cells in rows:
        out.append(Row(len(out), cells, "table", 1, table=1, header=rows[0]))
    out[len(above) + 1].is_header = True
    return Document("synthetic.pdf", "pdf", out, 1)


def said(item: str, row: int, kind: str, *values: tuple[str, int], **more: Any) -> Answer:
    base: Answer = dict.fromkeys(FieldAnswer.model_fields)
    base |= {"item_id": item, "answer": "STATED", "kind": kind, "row_id": f"R{row}"}
    base |= {"values": [{"text": t, "column": c} for t, c in values], "worth": "GUARANTEE"}
    return base | more


@pytest.fixture
def ask(register: Path, tmp_path: Path) -> Any:
    def run(doc: Document, *answers: Answer, statements: tuple[Answer, ...] = ()) -> CombinedResult:
        query = Query(
            {"SOLAR_GLASS": "FRONT_AR"}, target_product=PRODUCT, genre="SUPPLIER_DATASHEET"
        )
        exts = extract_own(doc, register, query)
        given = {a["item_id"] for a in answers}
        empty: Answer = dict.fromkeys(FieldAnswer.model_fields)
        rest = [
            empty | {"item_id": e.ctq_id, "answer": "NOT_STATED"}
            for e in exts
            if e.ctq_id not in given
        ]
        model = Model(json.dumps({"statements": statements, "items": [*answers, *rest]}))
        one = Decimal("1.00")
        budget = BudgetConfig(
            global_lifetime_usd=one,
            global_daily_usd=one,
            per_user_daily_usd=one,
            per_agent_daily_usd=one,
            per_request_max_usd=Decimal("0.05"),
            max_output_tokens_cap=25_000,
        )
        gateway = LLMGateway(
            model,
            SqliteLedger(tmp_path / "ledger.sqlite3"),
            PriceTable.from_toml(default_price_table_path()),
            budget,
            environ={},
        )
        got = run_combined(gateway, Job(doc, query, exts), register, ModelConfig("gpt-6-luna"))
        assert isinstance(got, CombinedResult) and not got.audit.problem
        assert (got.audit.input_tokens, got.audit.output_tokens) == (1000, 200)
        return got

    return run


def outcome(res: CombinedResult, item: str = TRANS) -> tuple[str, str, set[str]]:
    o = next(i for i in res.audit.items if i.ctq_id == item)
    return o.result, o.failed_check, {w[0] for w in o.warnings}


SPANISH = table(
    ["ELEMENTOS", "TÍPICO (%)", "GARANTIZADO (%)"], ["Transmitancia", "94.1", "93.5 mín."]
)
RIGHT = said(
    TRANS, 2, "MIN", ("93.5", 3), name_text="Transmitancia", limit_text="mín.", unit_text="%",
    worth_text="GARANTIZADO",
)  # fmt: skip


def test_the_schema_and_the_classes_agree() -> None:
    item = SCHEMA["properties"]["items"]["items"]
    assert item["required"] == list(FieldAnswer.model_fields)
    written = item["properties"]["values"]["anyOf"][0]["items"]
    assert written["required"] == list(Written.model_fields)
    assert item["properties"]["kind"]["anyOf"][0]["enum"] == list(KINDS)
    assert item["properties"]["worth"]["anyOf"][0]["enum"] == list(WORTHS)
    assert SCHEMA["required"] == list(FieldReply.model_fields)
    statement = SCHEMA["properties"]["statements"]["items"]
    assert statement["required"] == list(Statement.model_fields)
    assert statement["properties"]["meaning"]["enum"] == list(MEANINGS)
    assert statement["properties"]["covers"]["enum"] == list(COVERS)


def test_a_limit_in_another_language_is_shown_and_not_used_alone(ask: Any) -> None:
    res = ask(SPANISH, RIGHT)
    value = res.suggestions[TRANS].value
    assert (value["comparator"], value["lower"]) == ("MIN", "93.5")
    assert res.suggestions[TRANS].authority == "GUARANTEED"
    result, _, warnings = outcome(res)
    assert result == "CHECKED" and "NAME_BY_MODEL" in warnings  # only a note (ADR-059)
    kept = next(e for e in res.extractions if e.ctq_id == TRANS)
    assert kept.status == "NEEDS_REVIEW" and kept.value is None


def test_an_unknown_limit_word_becomes_a_question(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Transmission", "93.5 % wenigstens"])
    got = ask(doc, RIGHT | {"values": [{"text": "93.5", "column": 2}], "limit_text": "wenigstens",
                            "name_text": "Transmission", "worth_text": None})  # fmt: skip
    assert "LIMIT_BY_MODEL" in outcome(got)[2]
    # The model turns it round: the program cannot know, so the person is asked about the word.
    turned = ask(doc, RIGHT | {"kind": "MAX", "values": [{"text": "93.5", "column": 2}],
                               "limit_text": "wenigstens", "worth_text": None})  # fmt: skip
    assert "LIMIT_BY_MODEL" in outcome(turned)[2]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"kind": "MAX"}, "LIMIT_CONTRADICTED"),
        ({"values": [{"text": "95.3", "column": 3}]}, "NUMBER_NOT_IN_ROW"),
        ({"values": [{"text": "3.5", "column": 3}]}, "NUMBER_NOT_IN_ROW"),
        ({"limit_text": "garantizado siempre"}, "EVIDENCE_NOT_FOUND"),
        ({"unit_text": "MPa"}, "EVIDENCE_NOT_FOUND"),
        ({"row_id": "R99"}, "ROW_NOT_FOUND"),
        ({"values": []}, "ANSWER_INCOMPLETE"),
        ({"kind": "CATEGORY"}, "ANSWER_INCOMPLETE"),
    ],
)
def test_what_the_document_does_not_say_is_refused(ask: Any, change: Answer, code: str) -> None:
    res = ask(SPANISH, RIGHT | change)
    assert outcome(res)[:2] == ("REJECTED", code) and TRANS not in res.suggestions


def test_a_dropped_limit_is_only_text(ask: Any) -> None:
    res = ask(SPANISH, RIGHT | {"kind": "SINGLE", "limit_text": None})
    assert outcome(res)[:2] == ("AS_WRITTEN", "LIMIT_LEFT_OUT") and TRANS not in res.suggestions


def test_the_typical_column_cannot_borrow_the_limit(ask: Any) -> None:
    doc = table(["Item", "Typical (%)", "Guaranteed (%)"], ["Transmitancia", "94.1", "93.5 min"])
    res = ask(doc, RIGHT | {"values": [{"text": "94.1", "column": 2}], "limit_text": "min"})
    assert TRANS not in res.suggestions and outcome(res)[0] in ("REJECTED", "AS_WRITTEN")
    single = RIGHT | {"kind": "SINGLE", "values": [{"text": "94.1", "column": 2}]}
    got = ask(doc, single | {"limit_text": None, "worth_text": None})
    assert got.suggestions[TRANS].authority == "TYPICAL"  # the program knows this title


def test_unit_and_sign_may_stand_in_the_name_of_the_row(ask: Any) -> None:
    doc = table(["Item", PRODUCT], ["Lichtdurchgang % ≥", "93.5"])
    res = ask(doc, RIGHT | {"values": [{"text": "93.5", "column": 2}], "limit_text": "≥",
                            "name_text": "Lichtdurchgang", "worth_text": None})  # fmt: skip
    value = res.suggestions[TRANS].value
    assert (value["comparator"], value["lower"]) == ("MIN", "93.5")
    other = table(["Item", "SG-300", PRODUCT], ["Lichtdurchgang % ≥", "93.5", "91.0"])
    res = ask(other, RIGHT | {"values": [{"text": "93.5", "column": 2}], "limit_text": "≥"})
    assert TRANS not in res.suggestions


def test_a_unit_is_never_filled_in(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Druckspannung", "≥ 95"])
    ans = said(STRESS, 2, "MIN", ("95", 2), name_text="Druckspannung", limit_text="≥")
    res = ask(doc, ans)
    assert outcome(res, STRESS)[:2] == ("AS_WRITTEN", "UNIT_NOT_WRITTEN")
    doc = table(["Größe", "Wert"], ["Druckspannung", "≥ 13.5 ksi"])
    ans |= {"values": [{"text": "13.5", "column": 2}], "unit_text": "ksi"}
    value = ask(doc, ans).suggestions[STRESS].value
    assert Decimal(value["lower"]).quantize(Decimal("0.1")) == Decimal("93.1")


def test_a_range_with_a_lost_sign_is_a_question(ask: Any) -> None:
    doc = table(["Name", "Value"], ["Durchgang", "93,5 \uf0b8 94,5 %"])
    ans = said(TRANS, 2, "RANGE", ("93,5", 2), ("94,5", 2), name_text="Durchgang", unit_text="%")
    res = ask(doc, ans)
    value = res.suggestions[TRANS].value
    assert (value["lower"], value["upper"]) == ("93.5", "94.5")
    assert "LIMIT_BY_MODEL" in outcome(res)[2]
    turned = ans | {"values": list(reversed(ans["values"]))}
    assert TRANS not in ask(doc, turned).suggestions
    one = said(TRANS, 2, "SINGLE", ("93,5", 2), name_text="Durchgang", unit_text="%")
    doc = table(["Name", "Value"], ["Durchgang", "93.5 - 94.5 %"])
    one |= {"values": [{"text": "93.5", "column": 2}]}
    assert TRANS not in ask(doc, one).suggestions


KNOWN = table(["Item", "Specification"], ["Solar transmittance", "≥ 93.5 %"])
SAME = said(TRANS, 2, "MIN", ("93.5", 2), name_text="Solar transmittance", limit_text="≥",
            unit_text="%")  # fmt: skip


def test_the_rules_count_alone_only_if_the_model_agrees(ask: Any) -> None:
    agreed = ask(KNOWN, SAME)
    kept = next(e for e in agreed.extractions if e.ctq_id == TRANS)
    assert outcome(agreed)[0] == "AGREED" and kept.status == "STATED"
    silent = ask(KNOWN)
    assert outcome(silent) == ("RULES_ONLY", "", {"RULES_ONLY"})
    assert silent.suggestions[TRANS].value["lower"] == "93.5"
    assert next(e for e in silent.extractions if e.ctq_id == TRANS).status == "NEEDS_REVIEW"


@pytest.mark.parametrize("worth", ["TYPICAL", "NOT_DECLARED"])
def test_the_same_number_with_another_worth_is_a_difference(ask: Any, worth: str) -> None:
    """The rules must not call a value a promise if the model reads that it is none."""
    res = ask(KNOWN, SAME | {"worth": worth})
    assert outcome(res)[0] == "TWO_VALUES"
    assert [x.authority for x in res.both[TRANS]] == [
        "GUARANTEED",
        "UNDECLARED",  # the document holds no word such as "typical"
    ]
    assert next(e for e in res.extractions if e.ctq_id == TRANS).value is None


def test_the_estimate_of_the_second_design_asks_for_every_item(
    register: Path, tmp_path: Path
) -> None:
    doc = KNOWN
    query = Query({"SOLAR_GLASS": "FRONT_AR"}, target_product=PRODUCT, genre="SUPPLIER_DATASHEET")
    job = Job(doc, query, extract_own(doc, register, query))
    one = Decimal(1)
    budget = BudgetConfig(
        global_lifetime_usd=one,
        global_daily_usd=one,
        per_user_daily_usd=one,
        per_agent_daily_usd=one,
        per_request_max_usd=one,
        max_output_tokens_cap=25_000,
    )
    prices = PriceTable.from_toml(default_price_table_path())
    ledger = SqliteLedger(tmp_path / "l.sqlite3")
    gateway = LLMGateway(Model(""), ledger, prices, budget, environ={})
    more = (gateway, [job], register, ModelConfig("gpt-6-luna"))
    first, second = dry_run(*more), dry_run_combined(*more)
    assert second.open_items > first.open_items  # also what the rules have read
    assert (second.requests, second.reserve_micro_usd > 0) == (1, True)
    assert dry_run_combined(*more, store=ReplyStore(tmp_path)).requests == 1
    result = Job(doc, replace(query, genre="COA_OR_CERT"), job.extractions)
    assert dry_run_combined(gateway, [result], *more[2:]) == dry_run(gateway, [result], *more[2:])


def test_two_readings_are_both_shown_and_none_is_used(ask: Any) -> None:
    doc = table(["Item", "Specification"], ["Solar transmittance", "≥ 93.5 %"], ["Bow", "≤ 0.3 %"])
    wrong = SAME | {"row_id": "R3", "kind": "MAX", "limit_text": "≤", "name_text": "Bow"}
    res = ask(doc, wrong | {"values": [{"text": "0.3", "column": 2}]})
    assert outcome(res)[0] == "TWO_VALUES" and TRANS not in res.suggestions
    assert [x.value["comparator"] for x in res.both[TRANS]] == ["MIN", "MAX"]
    assert next(e for e in res.extractions if e.ctq_id == TRANS).value is None


def test_no_value_is_ever_used_without_the_rules(ask: Any) -> None:
    for doc, ans in ((SPANISH, RIGHT), (KNOWN, SAME | {"worth": "NOT_DECLARED"})):
        for e in ask(doc, ans).extractions:
            assert e.status != "STATED" or not e.reason.startswith("LLM_FALLBACK")


def test_every_code_is_an_alarm_unless_it_is_listed_as_a_note() -> None:
    assert {"NAME_BY_MODEL", "READ_AS", "RULES_NOT_READ", "UNKNOWN_WORD"} == NOTES
    assert NOTES < WARNINGS | NEW_WARNINGS
    assert is_alarm([("A_CODE_OF_TOMORROW", "")])
    assert is_alarm([("UNKNOWN_WORD", "x"), ("SECOND_VALUE", "")])
    assert not is_alarm([(n, "") for n in NOTES]) and not is_alarm([])


def test_a_harmless_doubt_of_the_rules_cannot_hide_a_worse_one() -> None:
    def doubt(*found: str, reason: str = "") -> tuple[str, str]:
        first = reason or f"UNEXPLAINED: {found[0]}"
        return rules_doubt(Extraction(TRANS, "NEEDS_REVIEW", reason=first, doubts=list(found)))

    assert doubt("WORD: softening")[0] == "RULES_NOT_READ"
    worse = doubt("WORD: softening", "NUMBER: Value: 87")
    assert worse == ("RULES_DOUBT", "UNEXPLAINED: NUMBER: Value: 87")
    assert doubt(reason="VALUE_UNREADABLE: LIMIT_FORM_MISSING")[0] == "RULES_NOT_READ"
    for reason in ("VALUE_UNREADABLE: SEVERAL_ROWS", "CONFLICT", "UNEXPLAINED: DISCLAIMER: x"):
        assert doubt(reason=reason)[0] == "RULES_DOUBT"


def test_a_worse_doubt_of_the_rules_reaches_the_person_as_an_alarm(ask: Any) -> None:
    doc = table(["Item", "Specification"], ["Solar transmittance", "≥ 93.5 %"], ["Haze", "≥ 91 %"])
    o = next(i for i in ask(doc, SAME).audit.items if i.ctq_id == TRANS)
    assert (o.result, o.failed_check, o.warnings[0][0]) == ("WARNED", "RULES_DOUBT", "RULES_DOUBT")


def test_a_comma_that_can_mean_two_numbers_is_an_alarm(ask: Any) -> None:
    doc = table(["Item", "Value"], ["Druckspannung", "≥ 1,200 MPa"])
    ans = said(STRESS, 2, "MIN", ("1,200", 2), name_text="Druckspannung", limit_text="≥")
    res = ask(doc, ans | {"unit_text": "MPa"})
    assert outcome(res, STRESS)[0] == "WARNED" and "NUMBER_AMBIGUOUS" in outcome(res, STRESS)[2]


RESULT = ["Lichtdurchgang % (≥)", "Grade A: 93.0", "95.2"]


def test_a_limit_sign_in_the_name_is_not_given_to_a_result(ask: Any) -> None:
    ans = said(TRANS, 2, "MIN", ("95.2", 3), name_text="Lichtdurchgang", limit_text="≥",
               unit_text="%")  # fmt: skip
    res = ask(table(["Item", "Guide line", "Standard"], RESULT), ans)
    assert outcome(res)[:2] == ("AS_WRITTEN", "LIMIT_OF_OTHER_COLUMN")
    assert TRANS not in res.suggestions
    for title in ("Specification", PRODUCT, "Min."):  # the title says that the limit is ours
        assert TRANS in ask(table(["Item", "Other", title], RESULT), ans).suggestions
    # Only one number in the row, beside its unit and the method: nothing else can be the limit.
    alone = table(["Item", "Unit", "Value", "Test"], [RESULT[0], "%", "95.2", "ISO 9050"])
    assert TRANS in ask(alone, ans).suggestions


def test_a_fraction_by_weight_that_the_reader_tore_apart(ask: Any) -> None:
    row = ["Lichtdurchgang", "% /", "min", "93.5"]
    ans = said(TRANS, 3, "MIN", ("93.5", 4), name_text="Lichtdurchgang", limit_text="min",
               unit_text="% /")  # fmt: skip

    def torn(above: str, below: str) -> Document:
        cells = [[PRODUCT], ["Issue: 1", "Page 1 of 1"], [above], row, [below]]
        return Document("s.pdf", "pdf", [Row(i, x, "text", 1) for i, x in enumerate(cells)], 1)

    assert ask(torn("w", "w w"), ans).suggestions[TRANS].value["lower"] == "93.5"
    # "%/K" is a temperature coefficient and no share.
    assert outcome(ask(torn("w", "K"), ans))[:2] == ("AS_WRITTEN", "UNIT_NOT_VALID")


def test_a_raised_figure_apart_and_a_tolerance_in_per_cent_are_no_other_unit(ask: Any) -> None:
    doc = table(["Item", "Value"], ["Druckspannung", "100 N/mm 2"], ["Dicke", "3.2 mm (±5%)"])
    one = said(STRESS, 2, "SINGLE", ("100", 2), name_text="Druckspannung", unit_text="N/mm 2")
    assert ask(doc, one).suggestions[STRESS].value["value"] == "100"
    two = said("GL.THICKNESS", 3, "NOMINAL_TOLERANCE", ("3.2", 2), ("5", 2), name_text="Dicke",
               unit_text="mm")  # fmt: skip
    value = ask(doc, two).suggestions["GL.THICKNESS"].value
    assert (value["nominal"], value["tol_plus"]) == ("3.2", "0.16")


@pytest.mark.parametrize("first", ["min. 1500", "typ. 45", "max. 30 A", "up to 85 °C"])
def test_a_first_row_of_worded_values_is_no_title(ask: Any, first: str) -> None:
    """ "min. 1500" in the first row was taken for a title, and its "min." for the whole column."""
    doc = table(["Item", "Value", "Unit"], ["Load", first, "Pa"], ["Transmission", "max. 5", "%"])
    right = RIGHT | {"row_id": "R3", "kind": "MAX", "values": [{"text": "5", "column": 2}]}
    right |= {"name_text": "Transmission", "limit_text": "max.", "worth_text": None}
    got = ask(doc, right)
    value = got.suggestions[TRANS].value
    assert (value["comparator"], value["upper"]) == ("MAX", "5")
    assert outcome(ask(doc, right | {"kind": "MIN"}))[1] == "LIMIT_CONTRADICTED"  # still refused


def test_a_reference_value_below_a_row_with_a_limit_stays_a_reference_value(ask: Any) -> None:
    doc = table(
        ["Item", "Value", "Unit"], ["Load", "min. 1500", "Pa"], ["Transmission", "typ. 94", "%"]
    )
    given: Answer = {"row_id": "R3", "kind": "SINGLE", "values": [{"text": "94", "column": 2}]}
    given |= {"name_text": "Transmission", "limit_text": None, "worth": "TYPICAL"}
    assert outcome(ask(doc, RIGHT | given | {"worth_text": "typ."}))[0] == "REFERENCE"


def test_a_title_row_with_a_number_in_a_name_still_counts(ask: Any) -> None:
    """A real second title row keeps its words: the limit in it holds for the column."""
    doc = table(
        ["Item", "Glass", "Glass"], ["", "Min.", "Typical"], ["Transmission", "93.5 %", "94 %"]
    )
    given: Answer = {
        "row_id": "R3",
        "values": [{"text": "93.5", "column": 2}],
        "limit_text": "Min.",
    }
    given |= {"name_text": "Transmission", "worth_text": None}
    assert ask(doc, RIGHT | given).suggestions[TRANS].value["comparator"] == "MIN"


# Words the rules do not know: otherwise they already say that the value is a reference value.
ONLY_INFORMATION = "Alle Angaben dienen lediglich der Orientierung."
NOTED = Document(
    KNOWN.path,
    KNOWN.format,
    [*KNOWN.rows, Row(len(KNOWN.rows), [ONLY_INFORMATION], "text", 1)],
    1,
)
NOTE: Answer = {
    "row_id": "R3",
    "text": ONLY_INFORMATION,
    "meaning": "INFORMATION_ONLY",
    "covers": "ALL_VALUES",
    "item_ids": None,
}


def worth(res: CombinedResult) -> str:
    return str(next(i for i in res.audit.items if i.ctq_id == TRANS).answer["worth"])  # type: ignore[index]


def test_a_statement_lowers_a_limit_the_model_still_calls_a_guarantee(ask: Any) -> None:
    """The fault of the final blind test (CA-151): the statement is read but not applied."""
    res = ask(NOTED, SAME, statements=(NOTE,))
    assert worth(res) == "TYPICAL" and TRANS in res.audit.statements[0]["changed"]
    assert next(e for e in res.extractions if e.ctq_id == TRANS).status == "NEEDS_REVIEW"
    shown = [*res.suggestions.values(), *(x[1] for x in res.both.values())]
    assert [x.authority for x in shown if x.ctq_id == TRANS] == ["TYPICAL"]
    one = NOTE | {"covers": "SOME_VALUES", "item_ids": [TRANS]}
    assert worth(ask(NOTED, SAME, statements=(one,))) == "TYPICAL"


@pytest.mark.parametrize(
    "change",
    [
        {"meaning": "LIABILITY_ONLY"},
        {"meaning": "PROMISE"},
        {"text": "All data in this sheet are typical values."},  # not in the document
        {"row_id": "R2"},
        {"text": "All"},
        {"covers": "SOME_VALUES", "item_ids": [STRESS]},
        {"covers": "SOME_VALUES", "item_ids": None},
    ],
)
def test_other_statements_change_nothing(ask: Any, change: Answer) -> None:
    res = ask(NOTED, SAME, statements=(NOTE | change,))
    assert worth(res) == "GUARANTEE" and res.audit.statements[0]["changed"] == []


def test_the_title_of_the_typical_column_says_nothing_about_the_guaranteed_one(ask: Any) -> None:
    """CA-153: 13 guarantees of two documents were lowered by the title of the column beside."""
    row = {"row_id": "R1", "covers": "SOME_VALUES", "item_ids": [TRANS]}
    typical = NOTE | row | {"text": "TÍPICO (%)"}
    promise = NOTE | row | {"text": "GARANTIZADO (%)", "meaning": "PROMISE"}
    for order in ((typical, promise), (promise, typical)):
        res = ask(SPANISH, RIGHT, statements=order)
        assert worth(res) == "GUARANTEE" and res.suggestions[TRANS].authority == "GUARANTEED"
    # A promise elsewhere in the document does not switch the remark off.
    title = NOTE | {"row_id": "R1", "text": "Specification", "meaning": "PROMISE"}
    assert worth(ask(NOTED, SAME, statements=(title, NOTE))) == "TYPICAL"


def test_a_statement_never_raises_the_worth(ask: Any) -> None:
    promise = NOTE | {"meaning": "PROMISE"}
    given = SAME | {"worth": "TYPICAL", "worth_text": ONLY_INFORMATION}
    assert worth(ask(NOTED, given, statements=(promise,))) == "TYPICAL"


REMARK = "以上数据仅供参考"


def noted(*rows: list[str], remark: str = REMARK) -> Document:
    doc = table(*rows)
    # Two cells: the rules do not take it for a remark about the whole document.
    extra = Row(len(doc.rows), [remark, "2026"], "text", 1)
    return Document(doc.path, doc.format, [*doc.rows, extra], 1)


def test_a_remark_the_model_gave_too_small_a_scope_leaves_the_worth_open(ask: Any) -> None:
    """CA-153: "for reference only" was found, but not applied to four limits."""
    doc = noted(["Item", "Value"], ["Lichtdurchgang", "≥ 93.5 %"])
    ans = SAME | {"name_text": "Lichtdurchgang"}
    small: Answer = {"row_id": "R3", "text": REMARK, "meaning": "INFORMATION_ONLY"}
    small |= {"covers": "SOME_VALUES", "item_ids": [STRESS]}
    res = ask(doc, ans, statements=(small,))
    assert worth(res) == "NOT_DECLARED" and res.suggestions[TRANS].authority != "GUARANTEED"
    assert res.audit.statements[-1]["changed"] == [TRANS]
    # The model may also overlook the remark altogether.
    assert worth(ask(doc, ans)) == "NOT_DECLARED"
    assert worth(ask(table(*[r.cells for r in doc.rows[1:3]]), ans)) == "GUARANTEE"


@pytest.mark.parametrize(
    ("remark", "left_open"),
    [
        ("Cette fiche technique est sans engagement et ne constitue pas un contrat", True),
        ("This sheet is not a contractual document", True),
        ("All information shall not be binding", True),
        ("Alle Angaben sind unverbindlich", True),
        ("本資料不具法律約束力", True),
        ("本文件不构成合同", True),
        # Common clauses that take no limit back.
        (
            "This data does not constitute any warranty other than conformity to specification",
            False,
        ),
        ("We may update the sheet at any time without any obligation to inform you", False),
        ("Delivery according to contract", False),
    ],
)
def test_a_document_without_commitment_leaves_the_worth_open(
    ask: Any, remark: str, left_open: bool
) -> None:
    """CA-155 (TI-2): the model took "sans engagement" for a clause on liability."""
    doc = noted(["Item", "Value"], ["Lichtdurchgang", "≥ 93.5 %"], remark=remark)
    clause: Answer = {"row_id": "R3", "text": remark, "meaning": "LIABILITY_ONLY"}
    clause |= {"covers": "ALL_VALUES", "item_ids": None}
    res = ask(doc, SAME | {"name_text": "Lichtdurchgang"}, statements=(clause,))
    assert worth(res) == ("NOT_DECLARED" if left_open else "GUARANTEE")


def test_iron_and_its_oxide_are_not_the_same_number(ask: Any) -> None:
    """CA-151 (CS-1), CA-155 (SA-1, SA-3). GL.IRON asks for the oxide, so plain Fe is too low."""
    item = "GL.IRON"
    for name, form in (("Eisen (Fe)", True), ("Eisen Fe2O3", False), ("Eisengehalt", False)):
        doc = table(["Größe", "Wert"], [name, "≤ 110 ppm"])
        ans = said(item, 2, "MAX", ("110", 2), name_text=name, limit_text="≤", unit_text="ppm")
        res = ask(doc, ans)
        assert (item in res.suggestions) is not form
        if form:
            assert outcome(res, item)[:2] == ("AS_WRITTEN", "OTHER_CHEMICAL_FORM")


@pytest.mark.parametrize(
    ("name", "aliases", "text", "other"),
    [
        ("Iron content", ("Fe", "Iron as Fe2O3"), "三氧化二铁 %", True),
        ("Iron content", ("Fe",), "Fe₂O₃ ppm", True),
        ("Iron content", ("Fe",), "FeO 2 3", True),  # the small digits were read apart
        ("Iron content", ("Fe",), "3) Fe O wt% 2 3 wt%", True),
        ("Iron content", ("Fe",), "Fe (Total)", False),
        ("Iron content", ("Fe",), "Fe O N", False),  # three elements in one line
        ("Iron content", ("Fe2O3",), "Fe2O3", False),  # its only formula is the oxide
        ("Iron content", ("Fe2O3",), "Fe", True),
        ("Purity", ("Assay",), "Fe2O3", False),
    ],
)
def test_the_form_of_iron(name: str, aliases: tuple[str, ...], text: str, other: bool) -> None:
    c = CtqSpec("X.IRON", "X", name, aliases, "NUMERIC", "MAX", "ppm", frozenset())
    assert bool(other_form_of_iron(c, [text, "≤ 5"])) is other


def test_the_rules_alone_do_not_take_iron_for_its_oxide_either(register: Path) -> None:
    query = Query({"SOLAR_GLASS": "FRONT_AR"}, target_product=PRODUCT, genre="SUPPLIER_DATASHEET")
    for name, status in (("Iron content", "STATED"), ("Iron content (Fe)", "NEEDS_REVIEW")):
        doc = table(["Item", "Value"], [name, "≤ 110 ppm"])
        got = next(e for e in extract_own(doc, register, query) if e.ctq_id == "GL.IRON")
        assert got.status == status, got.reason


def test_a_value_promised_by_its_own_words_keeps_its_worth_beside_a_remark(ask: Any) -> None:
    doc = noted(["Item", "Garantiert"], ["Lichtdurchgang", "≥ 93.5 % guaranteed"])
    assert worth(ask(doc, SAME | {"name_text": "Lichtdurchgang"})) == "GUARANTEE"
    doc = noted(["Item", "Guaranteed value"], ["Lichtdurchgang", "≥ 93.5 %"])
    column: Answer = {"row_id": "R1", "text": "Guaranteed value", "meaning": "PROMISE"}
    column |= {"covers": "SOME_VALUES", "item_ids": [TRANS]}
    ans = SAME | {"name_text": "Lichtdurchgang"}
    assert worth(ask(doc, ans, statements=(column,))) == "GUARANTEE"
    invented = column | {"text": "Guaranteed minimum"}  # not in the document
    assert worth(ask(doc, ans, statements=(invented,))) == "NOT_DECLARED"


def test_the_model_names_a_unit_the_program_cannot_spell(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Lichtdurchgang (Vol.-Prozent)", "≥ 93.5"])
    ans = SAME | {"name_text": "Lichtdurchgang", "unit_text": "Vol.-Prozent"}
    assert outcome(ask(doc, ans))[:2] == ("AS_WRITTEN", "UNIT_NOT_VALID")  # as before
    res = ask(doc, ans | {"unit_code": "%"})
    assert res.suggestions[TRANS].value["lower"] == "93.5"
    assert outcome(res)[0] == "WARNED" and "UNIT_BY_MODEL" in outcome(res)[2]  # an alarm
    for code in ("OTHER", "MPa", "per cent", None):  # not an entry of the item's list
        assert TRANS not in ask(doc, ans | {"unit_code": code}).suggestions
    missing = ans | {"unit_code": "%", "unit_text": "Gewichtsprozent"}
    assert TRANS not in ask(doc, missing).suggestions  # words that are not in the document


def test_the_program_converts_the_chosen_unit(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Druckspannung [Newton je mm²]", "≥ 95"], ["B", "≥ 12.8 ksi"])
    ans = said(STRESS, 2, "MIN", ("95", 2), name_text="Druckspannung", limit_text="≥")
    ans |= {"unit_text": "Newton je mm²"}
    assert ask(doc, ans | {"unit_code": "MPa"}).suggestions[STRESS].value["lower"] == "95"
    value = ask(doc, ans | {"unit_code": "ksi"}).suggestions[STRESS].value
    assert Decimal(value["lower"]).quantize(Decimal("0.1")) == Decimal("655.0")


def test_a_choice_against_the_unit_beside_the_value_is_refused_or_told(ask: Any) -> None:
    doc = table(["Größe", "Unit", "Wert"], ["Druckspannung (Pfund)", "ksi", "≥ 13.5"])
    ans = said(STRESS, 2, "MIN", ("13.5", 3), name_text="Druckspannung", limit_text="≥")
    wrong = ans | {"unit_text": "Pfund", "unit_code": "MPa"}
    assert STRESS not in ask(doc, wrong).suggestions
    # The program knows the unit itself: it counts, and the other opinion is an alarm.
    res = ask(doc, ans | {"unit_text": "ksi", "unit_code": "MPa"})
    value = Decimal(res.suggestions[STRESS].value["lower"])
    assert value.quantize(Decimal("0.1")) == Decimal("93.1")
    assert "UNIT_BY_MODEL" in outcome(res, STRESS)[2]
    same = ask(doc, ans | {"unit_text": "ksi", "unit_code": "ksi"})
    assert "UNIT_BY_MODEL" not in outcome(same, STRESS)[2]
    none = ask(doc, ans | {"unit_text": "ksi", "unit_code": "OTHER"})  # no opinion on the unit
    assert STRESS in none.suggestions and "UNIT_BY_MODEL" not in outcome(none, STRESS)[2]


@pytest.mark.parametrize(
    ("cells", "units", "right"),
    [
        (("95", "13.78"), "MPa; ksi", True),
        (("95", "13.78"), "MPa (ksi)", True),
        (("95", "20.1"), "MPa; ksi", False),  # not the same value
        (("95", "13.78"), "MPa; foo", False),  # cannot be compared
        (("95", "13.78"), "MPa", False),
        (("95", "95"), "MPa", True),  # the same number twice
        (("95", "96"), "MPa", False),
    ],
)
def test_one_value_in_two_units_only_if_both_agree(
    ask: Any, cells: tuple[str, str], units: str, right: bool
) -> None:
    doc = table(["Größe", "Unit", "A", "B"], ["Druckspannung", units, *cells])
    ans = said(STRESS, 2, "SINGLE", (cells[0], 3), (cells[1], 4), name_text="Druckspannung")
    res = ask(doc, ans | {"unit_text": units})
    assert (STRESS in res.suggestions) is right
    if right:
        assert res.suggestions[STRESS].value["value"] == "95"
    else:
        assert outcome(res, STRESS)[1] == "ANSWER_INCOMPLETE"


def test_the_list_of_units() -> None:
    assert offered("degC") == ["°C", "°F", "K", "OTHER"]
    assert convert(Decimal(212), choices("degC")["°F"]) == Decimal(100)
    assert convert(Decimal(9), choices("degC")["°F"], difference=True) == Decimal(5)
    for unit in UNIT_FORMS:
        by = list(choices(unit).values())
        assert len(by) == len(set(by)) and by[0] == (Decimal(1), Decimal(0))
        for form, factor in choices(unit).items():
            assert conversion_of(form, unit) == factor or form == SCALE, (unit, form)
    assert conversion_of("mPa", "MPa") is None  # a thousandth, not a million
    assert conversion_of("Lb/ft3", "g/cm3") == conversion_of("lb/ft3", "g/cm3")
    assert [number(x) for x in ("15 x 10^6", "1014", "10 14")] == [15_000_000, 1014, None]


def test_a_reply_must_have_statements_only_since_they_are_asked_for() -> None:
    old = json.dumps({"items": []})
    assert parse(old) is None
    assert parse(old, ("3.0.0", "3.0.0")) is None
    assert parse(old, ("2.0.0", "2.0.0")) == FieldReply(statements=[], items=[])


def test_paid_replies_to_the_question_without_statements_stay_usable(
    register: Path, tmp_path: Path
) -> None:
    query = Query({"SOLAR_GLASS": "FRONT_AR"}, target_product=PRODUCT, genre="SUPPLIER_DATASHEET")
    job = Job(KNOWN, query, extract_own(KNOWN, register, query))
    config, store = ModelConfig("gpt-6-luna"), ReplyStore(tmp_path / "store")
    made = prepare(job, register, config)
    assert not isinstance(made, str)
    view, items, _, new = made
    assert new is not None
    old = build(view, items, config, EARLIER_VERSIONS[-1])
    assert "unit_choices" in json.dumps(new.request.payload)
    assert old.key != new.key and "statements" not in json.dumps(old.request.payload)
    empty: Answer = dict.fromkeys(FieldAnswer.model_fields)
    answers = [
        SAME if c.ctq_id == TRANS else empty | {"item_id": c.ctq_id, "answer": "NOT_STATED"}
        for c in items
    ]
    one = Decimal(1)
    budget = BudgetConfig(
        global_lifetime_usd=one,
        global_daily_usd=one,
        per_user_daily_usd=one,
        per_agent_daily_usd=one,
        per_request_max_usd=one,
        max_output_tokens_cap=25_000,
    )
    model = Model("")
    prices = PriceTable.from_toml(default_price_table_path())
    gateway = LLMGateway(model, SqliteLedger(tmp_path / "l.sqlite3"), prices, budget, environ={})
    assert not store.save(old.key, json.dumps({"items": answers}))
    audit = run_combined(gateway, job, register, config, store).audit
    assert (audit.source, audit.prompt_version, audit.request_key) == ("STORE", "2.0.0", old.key)
    assert dry_run_combined(gateway, [job], register, config, store).stored == 1
    # The reply to the current question comes first.
    assert not store.save(new.key, json.dumps({"statements": [], "items": answers}))
    again = run_combined(gateway, job, register, config, store).audit
    assert (again.prompt_version, again.request_key) == (VERSION[0], new.key)
    assert not model.calls
