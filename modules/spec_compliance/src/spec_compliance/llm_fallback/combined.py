"""Second design of the AI version (ADR-058): every item goes to the model, and the rules are a
second opinion instead of a gate.

Nothing the model says is used without a person: its values are only in ``suggestions``. A value
of the rules counts alone only if the model reads the same one. Certificates keep the first
design, because there the question is which number is the result.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from llm_gateway import LLMGateway
from spec_compliance.assessment.plausibility import (
    listed_categories,
    load_category_forms,
    register_ranges,
)
from spec_compliance.llm_fallback import fields_checks
from spec_compliance.llm_fallback.checks import CheckFailed
from spec_compliance.llm_fallback.fields_request import (
    EARLIER_VERSIONS,
    VERSION,
    FieldAnswer,
    build,
    parse,
)
from spec_compliance.llm_fallback.request import BuiltRequest, ModelConfig
from spec_compliance.llm_fallback.runner import (
    MARKER,
    NEEDS_PERSON,
    Audit,
    DryRun,
    FallbackResult,
    ItemOutcome,
    Job,
    Prepared,
    _prepare,
    _problem,
    _reply_text,
    dry_run,
    run_fallback,
)
from spec_compliance.llm_fallback.select import RulesView, rules_view
from spec_compliance.llm_fallback.store import ReplyStore, sha256
from spec_compliance.v3.extract import Extraction
from spec_compliance.v3.names import Names
from spec_compliance.v3.register import CtqSpec

_NUMBERS = ("lower", "upper", "nominal", "tol_plus", "tol_minus", "value")


@dataclass(frozen=True, slots=True)
class CombinedResult(FallbackResult):
    # Two readings that do not agree, by item: (rules, model). A person chooses.
    both: dict[str, tuple[Extraction, Extraction]] = field(default_factory=dict)


def items_to_ask(view: RulesView, job: Job) -> tuple[tuple[CtqSpec, ...], dict[str, str]]:
    """All items with a value; statements such as certificates are always for a person."""
    variant = view.query.families[view.family.code]
    count = Counter(e.ctq_id for e in job.extractions)
    ctqs = {c.ctq_id: c for c in view.family.ctqs}
    asked, closed = [], {}
    for e in job.extractions:
        c = ctqs.get(e.ctq_id)
        if count[e.ctq_id] > 1:
            closed[e.ctq_id] = "DUPLICATE_EXTRACTION"
        elif c is None or not c.applies_to(variant):
            closed[e.ctq_id] = "NOT_AN_ITEM_OF_THIS_MATERIAL"
        elif c.kind not in ("NUMERIC", "CATEGORICAL"):
            closed[e.ctq_id] = "ATTESTATION"
        else:
            asked.append(c)
    return tuple(asked), closed


def prepare(
    job: Job, register: Path, config: ModelConfig
) -> tuple[RulesView, tuple[CtqSpec, ...], dict[str, str], BuiltRequest | None] | str:
    view = rules_view(job.doc, register, job.query)
    if isinstance(view, str):
        return view
    items, closed = items_to_ask(view, job)
    return view, items, closed, build(view, items, config) if items else None


def _requests(job: Job, register: Path, config: ModelConfig) -> Prepared | str:
    if job.query.genre == "COA_OR_CERT":  # as ``run_combined``
        return _prepare(job, register, config)
    prepared = prepare(job, register, config)
    if isinstance(prepared, str):
        return prepared
    view, items, closed, built = prepared
    if built is None:
        return view, items, closed, []
    earlier = [build(view, items, config, v) for v in EARLIER_VERSIONS]
    return view, items, closed, [built, *earlier]


def dry_run_combined(
    gateway: LLMGateway,
    jobs: Iterable[Job],
    register: Path,
    config: ModelConfig,
    store: ReplyStore | None = None,
) -> DryRun:
    """What ``run_combined`` would need. Calls nothing and reserves nothing."""
    return dry_run(gateway, jobs, register, config, store, _requests)


def same_worth(a: Extraction, b: Extraction) -> bool:
    """Both call it a promise, both a reference value, or both leave it open."""
    return NEEDS_PERSON.get(str(a.authority)) == NEEDS_PERSON.get(str(b.authority))


def same_value(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> bool:
    if a is None or b is None or a["comparator"] != b["comparator"]:
        return False
    if a["comparator"] == "CATEGORICAL":
        return {x.lower() for x in a["allowed"]} == {x.lower() for x in b["allowed"]}
    return all(a.get(k) == b.get(k) for k in _NUMBERS)


def _judge(
    view: RulesView, names: Names, c: CtqSpec, answers: list[FieldAnswer], known: tuple[Any, ...]
) -> tuple[ItemOutcome, Extraction | None]:
    if len(answers) != 1:
        code = "ANSWER_MISSING" if not answers else "ANSWER_DUPLICATED"
        return ItemOutcome(c.ctq_id, "REJECTED", code), None
    ans = answers[0]
    # ``role`` as in the first design, so that both are measured in the same way.
    said = ans.model_dump() | {"role": ans.worth}
    if ans.answer != "STATED":
        if ans.values or ans.row_id:
            return ItemOutcome(c.ctq_id, "REJECTED", "ANSWER_CONTRADICTS_ITSELF", "", said), None
        return ItemOutcome(c.ctq_id, ans.answer, answer=said), None
    try:
        ext, warnings = fields_checks.check_fields(view, names, c, ans, *known)
    except CheckFailed as why:
        if why.code in fields_checks.AS_WRITTEN:
            try:
                source = fields_checks.text_of_row(view, names, c, ans)
            except CheckFailed as harder:
                why = harder
            else:
                shown = ItemOutcome(c.ctq_id, "AS_WRITTEN", why.code, why.detail, said)
                return replace(shown, source=source), None
        return ItemOutcome(c.ctq_id, "REJECTED", why.code, why.detail, said), None
    except Exception as err:  # an unforeseen text must never become a value or stop the review
        return ItemOutcome(c.ctq_id, "REJECTED", "CHECK_ERROR", type(err).__name__, said), None
    warnings = sorted(warnings, key=lambda w: w[0] in fields_checks.NOTES)  # alarms first
    alarm = fields_checks.is_alarm(warnings)
    # CHECKED may carry notes; WARNED has at least one alarm.
    kind = NEEDS_PERSON.get(str(ext.authority)) or ("WARNED" if alarm else "CHECKED")
    code, detail = warnings[0] if warnings and kind == "WARNED" else ("", "")
    return ItemOutcome(c.ctq_id, kind, code, detail, said, tuple(warnings)), ext


def _to_person(e: Extraction, why: str) -> Extraction:
    reason = f"{e.reason}; {why}" if e.reason else why
    return replace(e, status="NEEDS_REVIEW", value=None, reason=reason)


def run_combined(
    gateway: LLMGateway,
    job: Job,
    register: Path,
    config: ModelConfig,
    store: ReplyStore | None = None,
) -> FallbackResult:
    """Ask for all items, check each answer and compare it with the rules."""
    if job.query.genre == "COA_OR_CERT":
        return run_fallback(gateway, job, register, config, store)
    audit = Audit(*VERSION, config.model)
    unchanged = tuple(job.extractions)
    prepared = prepare(job, register, config)
    if isinstance(prepared, str):
        audit.not_sent = {e.ctq_id: prepared for e in unchanged}
        return CombinedResult(unchanged, audit)
    view, items, audit.not_sent, built = prepared
    if built is None:
        return CombinedResult(unchanged, audit)
    reply = None
    audit.request_key = built.key
    if store is not None:
        # The current question first; earlier ones are only looked up and never sent.
        for old in (built, *(build(view, items, config, v) for v in EARLIER_VERSIONS)):
            text, problem = store.load(old.key)
            audit.store_problem = audit.store_problem or problem
            reply = parse(text, old.version) if text is not None else None
            if text is not None and reply is not None:
                audit.request_key = old.key
                audit.prompt_version, audit.schema_version = old.version
                audit.source, audit.reply_sha256 = "STORE", sha256(text)
                break
    if reply is None:
        try:
            result = gateway.call(built.request)
        except Exception as err:
            audit.problem = _problem(err)
        else:
            usage = result.response.usage
            audit.source, audit.attempt_id = "CALL", result.attempt_id
            audit.actual_micro_usd = result.actual_micro
            audit.input_tokens, audit.output_tokens = usage.input_tokens, usage.output_tokens
            text, audit.problem = _reply_text(result.response)
            if text is not None:
                audit.reply_sha256, reply = sha256(text), parse(text)
                if reply is None:
                    audit.problem = "REPLY_NOT_VALID"
                elif store is not None:
                    problem = store.save(built.key, text)
                    audit.store_problem = "; ".join(x for x in (audit.store_problem, problem) if x)
    if reply is None:
        audit.items = [ItemOutcome(c.ctq_id, "NO_REPLY", audit.problem) for c in items]
        return CombinedResult(unchanged, audit)
    asked = {c.ctq_id for c in items}
    audit.unrequested_items = sorted({a.item_id for a in reply.items} - asked)
    said, audit.statements = fields_checks.apply_statements(view, reply)
    said, note = fields_checks.leave_worth_open(view, said, reply)
    audit.statements += [note] if note else []
    marker = f"{MARKER}: value proposed by {config.model}, prompt {audit.prompt_version}, checked"
    names = Names(view.family.ctqs)
    known = (register_ranges(register), load_category_forms(), marker, listed_categories(register))
    rules = {e.ctq_id: e for e in unchanged}
    out = dict(rules)
    suggestions: dict[str, Extraction] = {}
    both: dict[str, tuple[Extraction, Extraction]] = {}
    for c in items:
        e = rules[c.ctq_id]
        answers = [a for a in said if a.item_id == c.ctq_id]
        outcome, ext = _judge(view, names, c, answers, known)
        read = e.status == "STATED" and e.value is not None
        if read and ext is not None:
            if same_value(e.value, ext.value) and same_worth(e, ext):
                outcome = replace(outcome, result="AGREED")
            else:
                outcome = replace(outcome, result="TWO_VALUES")
                both[c.ctq_id] = (e, ext)
                out[c.ctq_id] = _to_person(e, "LLM_OTHER_VALUE")
        elif read:
            # The rules stand alone: a person looks, the value is not lost.
            why = outcome.failed_check or outcome.result
            outcome = replace(outcome, result="RULES_ONLY", warnings=(("RULES_ONLY", why),))
            suggestions[c.ctq_id] = e
            out[c.ctq_id] = _to_person(e, f"LLM_RULES_ONLY: {why}")
        elif ext is not None:
            if e.reason:
                doubt = fields_checks.rules_doubt(e)
                alarm = fields_checks.is_alarm([doubt])
                if alarm and outcome.result == "CHECKED":
                    outcome = replace(
                        outcome, result="WARNED", failed_check=doubt[0], detail=doubt[1]
                    )
                both_ways = (doubt, *outcome.warnings) if alarm else (*outcome.warnings, doubt)
                outcome = replace(outcome, warnings=both_ways)
            suggestions[c.ctq_id] = ext
            out[c.ctq_id] = _to_person(e, f"LLM_PROPOSAL: {outcome.failed_check or outcome.result}")
        elif outcome.result in ("REJECTED", "AS_WRITTEN"):
            out[c.ctq_id] = _to_person(e, f"LLM_REJECTED: {outcome.failed_check}")
        audit.items.append(outcome)
    return CombinedResult(tuple(out[e.ctq_id] for e in unchanged), audit, suggestions, both)
