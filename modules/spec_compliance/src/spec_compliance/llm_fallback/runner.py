"""Run the fallback for one document. Nothing here raises for a failed call or a bad reply:
the open items then stay with a person, and the audit record says why."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from llm_gateway import (
    BudgetExceededError,
    GatewayError,
    KillSwitchActiveError,
    LLMGateway,
    ProviderOutcomeUnknownError,
)
from llm_gateway.provider import ProviderResponse, ResponseStatus
from spec_compliance.assessment.plausibility import (
    PlausibleRange,
    listed_categories,
    load_category_forms,
    register_ranges,
)
from spec_compliance.llm_fallback.checks import (
    AS_WRITTEN,
    STRONG,
    CheckFailed,
    as_written,
    check_answer,
)
from spec_compliance.llm_fallback.request import (
    EARLIER_VERSIONS,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    BuiltRequest,
    ItemAnswer,
    ModelConfig,
    Reply,
    build_request,
    parse_reply,
)
from spec_compliance.llm_fallback.select import RulesView, rules_view, select
from spec_compliance.llm_fallback.store import ReplyStore, sha256
from spec_compliance.v3.extract import Extraction, Query
from spec_compliance.v3.names import Names
from spec_compliance.v3.reader import Document
from spec_compliance.v3.register import CtqSpec

# What a value is worth is not settled (ADR-049): authority of the extraction -> result.
NEEDS_PERSON = {"UNDECLARED": "BASIS_OPEN", "TYPICAL": "REFERENCE"}
MARKER = "LLM_FALLBACK"  # start of ``Extraction.reason`` of every value a model proposed


@dataclass(frozen=True, slots=True)
class Job:
    """One document with the rules' extractions (from ``extract_own``)."""

    doc: Document
    query: Query
    extractions: Sequence[Extraction]


@dataclass(frozen=True, slots=True)
class ItemOutcome:
    ctq_id: str
    # FILLED | WARNED | BASIS_OPEN | REFERENCE | AS_WRITTEN | NOT_STATED | UNCLEAR | REJECTED
    # | NO_REPLY. AS_WRITTEN: only text, no value (ADR-053); it never enters ``suggestions``.
    result: str
    failed_check: str = ""
    detail: str = ""
    answer: dict[str, Any] | None = None  # what the model said; never used as evidence
    warnings: tuple[tuple[str, str], ...] = ()  # (code, detail)
    source: dict[str, Any] | None = None  # AS_WRITTEN: {"where": ..., "quote": ...}


@dataclass(slots=True)
class Audit:
    prompt_version: str
    schema_version: str
    model: str
    request_key: str | None = None
    source: str = "NONE"  # CALL | STORE | NONE
    attempt_id: str | None = None  # ledger reference
    actual_micro_usd: int = 0
    input_tokens: int = 0  # of the call; 0 for a stored reply
    output_tokens: int = 0  # with the hidden reasoning tokens
    reply_sha256: str | None = None
    problem: str = ""  # why there is no usable reply
    store_problem: str = ""
    unrequested_items: list[str] = field(default_factory=list)
    not_sent: dict[str, str] = field(default_factory=dict)
    items: list[ItemOutcome] = field(default_factory=list)
    # Second design only: what the document says about its values, and the items it changed.
    statements: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class FallbackResult:
    extractions: tuple[Extraction, ...]  # same items and order as the input
    audit: Audit
    # Values to show to a person, by item. Only FILLED ones are also in ``extractions``; the
    # others stay at NEEDS_REVIEW there and must not reach the rule engine without a person.
    suggestions: dict[str, Extraction] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DryRun:
    requests: int  # calls that would be made; stored replies and closed documents need none
    stored: int
    open_items: int
    reserve_micro_usd: int  # sum of the gateway's worst-case reserve per request
    refused: tuple[str, ...]  # requests the gateway would refuse, with the reason
    not_sent: tuple[str, ...] = ()  # why a whole document stays with a person


type Prepared = tuple[RulesView, tuple[CtqSpec, ...], dict[str, str], list[BuiltRequest]]


def _prepare(job: Job, register: Path, config: ModelConfig) -> Prepared | str:
    """The view, the open items, the closed ones, and the request: the current version first,
    then the earlier ones, which are only looked up in the store."""
    view = rules_view(job.doc, register, job.query)
    if isinstance(view, str):
        return view
    items, closed = select(view, job.extractions)
    if not items:
        return view, items, closed, []
    earlier = [build_request(view, items, config, v) for v in EARLIER_VERSIONS]
    return view, items, closed, [build_request(view, items, config), *earlier]


def dry_run(
    gateway: LLMGateway,
    jobs: Iterable[Job],
    register: Path,
    config: ModelConfig,
    store: ReplyStore | None = None,
    prepare: Callable[[Job, Path, ModelConfig], Prepared | str] | None = None,
) -> DryRun:
    """What a run would need. Calls nothing and reserves nothing."""
    requests = stored = items = reserve = 0
    refused: list[str] = []
    not_sent: list[str] = []
    seen: set[str] = set()
    for job in jobs:
        prepared = (prepare or _prepare)(job, register, config)
        if isinstance(prepared, str):
            not_sent.append(prepared)
            continue
        if not prepared[3]:
            continue
        built = prepared[3][0]
        items += len(prepared[1])
        if store is not None and (
            built.key in seen or any(store.load(b.key)[0] is not None for b in prepared[3])
        ):
            stored += 1
            continue
        try:
            reserve += gateway.preflight_reserve_micro(built.request)
        except GatewayError as err:
            refused.append(f"{job.doc.path}: {type(err).__name__}: {err}")
            continue
        seen.add(built.key)
        requests += 1
    return DryRun(requests, stored, items, reserve, tuple(refused), tuple(not_sent))


def _problem(err: Exception) -> str:
    known = {
        KillSwitchActiveError: "KILL_SWITCH_ACTIVE",
        BudgetExceededError: "BUDGET_EXCEEDED",
        ProviderOutcomeUnknownError: "OUTCOME_UNKNOWN",
    }
    return known.get(type(err), f"CALL_FAILED: {type(err).__name__}")


def _reply_text(response: ProviderResponse) -> tuple[str | None, str]:
    """(text, "") or (None, problem).

    Agreement with the future provider adapter: ``output`` is the output text, and
    ``raw_meta["refusal"]`` is set when the model refused. To be verified in V8."""
    if response.status is not ResponseStatus.COMPLETED:
        return None, "INCOMPLETE_RESPONSE"
    if response.raw_meta.get("refusal"):
        return None, "MODEL_REFUSED"
    if not isinstance(response.output, str) or not response.output.strip():
        return None, "EMPTY_REPLY"
    return response.output, ""


def _fetch(
    gateway: LLMGateway, versions: list[BuiltRequest], store: ReplyStore | None, audit: Audit
) -> Reply | None:
    built = versions[0]
    audit.request_key = built.key
    for old in versions if store is not None else ():
        assert store is not None
        text, problem = store.load(old.key)
        audit.store_problem = audit.store_problem or problem
        reply = parse_reply(text) if text is not None else None
        if text is not None and reply is not None:
            audit.request_key = old.key
            audit.prompt_version, audit.schema_version = old.version
            audit.source, audit.reply_sha256 = "STORE", sha256(text)
            return reply
    try:
        result = gateway.call(built.request)  # one call; the gateway owns rate-limit retries
    except Exception as err:  # a failed ledger must not stop the review either
        audit.problem = _problem(err)
        return None
    audit.source, audit.attempt_id = "CALL", result.attempt_id
    audit.actual_micro_usd = result.actual_micro
    if (usage := result.response.usage) is not None:
        audit.input_tokens, audit.output_tokens = usage.input_tokens, usage.output_tokens
    text, audit.problem = _reply_text(result.response)
    if text is None:
        return None
    audit.reply_sha256 = sha256(text)
    reply = parse_reply(text)
    if reply is None:
        audit.problem = "REPLY_NOT_VALID"
        return None
    if store is not None and (problem := store.save(built.key, text)):
        audit.store_problem = "; ".join(x for x in (audit.store_problem, problem) if x)
    return reply


def _judge(
    view: RulesView,
    names: Names,
    ctq: CtqSpec,
    answers: list[ItemAnswer],
    ranges: Mapping[str, PlausibleRange],
    forms: Mapping[str, re.Pattern[str]],
    marker: str,
    listed: Mapping[str, tuple[str, ...]],
) -> tuple[ItemOutcome, Extraction | None]:
    if len(answers) != 1:
        code = "ANSWER_MISSING" if not answers else "ANSWER_DUPLICATED"
        return ItemOutcome(ctq.ctq_id, "REJECTED", code), None
    ans = answers[0]
    said = ans.model_dump()
    given = (ans.role, ans.value_text, ans.quote, ans.row_id)
    if ans.answer != "STATED":
        if any(x is not None for x in given):
            return ItemOutcome(ctq.ctq_id, "REJECTED", "ANSWER_CONTRADICTS_ITSELF", "", said), None
        return ItemOutcome(ctq.ctq_id, ans.answer, answer=said), None
    try:
        ext, warnings = check_answer(view, names, ctq, ans, ranges, forms, marker, listed)
    except CheckFailed as why:
        if why.code in AS_WRITTEN:
            try:
                source = as_written(view, names, ctq, ans)
            except CheckFailed as harder:
                why = harder
            else:
                shown = ItemOutcome(ctq.ctq_id, "AS_WRITTEN", why.code, why.detail, said)
                return replace(shown, source=source), None
        return ItemOutcome(ctq.ctq_id, "REJECTED", why.code, why.detail, said), None
    except Exception as err:  # an unforeseen text must never become a value or stop the review
        return ItemOutcome(ctq.ctq_id, "REJECTED", "CHECK_ERROR", type(err).__name__, said), None
    warnings = sorted(warnings, key=lambda w: w[0] not in STRONG)  # stable: strong ones first
    if kind := NEEDS_PERSON.get(str(ext.authority)):
        return ItemOutcome(ctq.ctq_id, kind, "", "", said, tuple(warnings)), ext
    if warnings:
        code, detail = warnings[0]
        return ItemOutcome(ctq.ctq_id, "WARNED", code, detail, said, tuple(warnings)), ext
    return ItemOutcome(ctq.ctq_id, "FILLED", answer=said), ext


def run_fallback(
    gateway: LLMGateway,
    job: Job,
    register: Path,
    config: ModelConfig,
    store: ReplyStore | None = None,
) -> FallbackResult:
    """Ask the model for the open items and keep only answers that pass every check.

    Items the model does not fill keep the rules' extraction. A rejected value or one with a
    warning turns into NEEDS_REVIEW, because the document may state something a person should
    read. Values with a warning are only in ``suggestions``.
    """
    audit = Audit(PROMPT_VERSION, SCHEMA_VERSION, config.model)
    unchanged = tuple(job.extractions)
    prepared = _prepare(job, register, config)
    if isinstance(prepared, str):
        audit.not_sent = {e.ctq_id: prepared for e in unchanged}
        return FallbackResult(unchanged, audit)
    view, items, audit.not_sent, built = prepared
    if not built:
        return FallbackResult(unchanged, audit)
    reply = _fetch(gateway, built, store, audit)
    if reply is None:
        audit.items = [ItemOutcome(c.ctq_id, "NO_REPLY", audit.problem) for c in items]
        return FallbackResult(unchanged, audit)
    asked = {c.ctq_id for c in items}
    count = Counter(a.item_id for a in reply.items)
    audit.unrequested_items = sorted(count.keys() - asked)
    marker = f"{MARKER}: value proposed by {config.model}, prompt {audit.prompt_version}, checked"
    names = Names(view.family.ctqs)
    ranges, forms = register_ranges(register), load_category_forms()
    listed = listed_categories(register)
    filled: dict[str, Extraction] = {}
    warned: dict[str, Extraction] = {}
    rejected: dict[str, str] = {}
    for c in items:
        answers = [a for a in reply.items if a.item_id == c.ctq_id]
        outcome, ext = _judge(view, names, c, answers, ranges, forms, marker, listed)
        audit.items.append(outcome)
        if ext is not None and outcome.result == "FILLED":
            filled[c.ctq_id] = ext
        elif ext is not None:
            warned[c.ctq_id] = ext
            rejected[c.ctq_id] = f"LLM_WARNING: {outcome.failed_check or outcome.result}"
        elif outcome.result in ("REJECTED", "AS_WRITTEN"):
            rejected[c.ctq_id] = f"LLM_REJECTED: {outcome.failed_check}"
    out = []
    for e in unchanged:
        if e.ctq_id in filled:
            e = filled[e.ctq_id]
        elif why := rejected.get(e.ctq_id):
            reason = f"{e.reason}; {why}" if e.reason else why
            e = replace(e, status="NEEDS_REVIEW", reason=reason)
        out.append(e)
    return FallbackResult(tuple(out), audit, filled | warned)
