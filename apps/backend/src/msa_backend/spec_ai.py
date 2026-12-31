"""AI-assisted version of the SPEC website: password, spending limits, suggestions (ADR-040).

The model proposes values. The program checks each proposal against the document: it refuses
what is not written there and warns where the meaning is in doubt. A person must accept a
proposal, and confirm its warnings one by one by name; then the rule engine decides.

There are two designs. In the first, only items the rules could not read are asked, so a
suggestion never changes a result by itself. In the second (ADR-058) every item is asked: where
the model does not confirm a value of the rules, that result is withdrawn until a person chooses.

Off by default. It needs ``MSA_SPEC_AI_ENABLED`` and a password verifier. With an API key and
the LLM kill switch off it is "live". Without a key it is "replay": it can only show the stored
replies that ship with the samples, and never calls a provider. In live mode a sample is asked
again; its stored reply is shown only if the model gives no usable answer, and is marked.

A visitor's own document is sent only after the visitor agreed to that for this document
(ADR-043); its origin is not known (ADR-041). On Cloud Run the spend ledger must be durable, or
a restart would reset the limits. The password state is kept in memory for one instance.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from llm_gateway import LLMGateway, PriceTable
from llm_gateway.budget import BudgetConfig
from llm_gateway.gateway import KILL_SWITCH_ENV, Ledger
from llm_gateway.gcs_ledger import GcsLedger
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import default_price_table_path, usd_to_micro_ceil
from llm_gateway.provider import ProviderRequest, ProviderResponse
from llm_gateway.providers.openai_responses import OPENAI_URL, OpenAIResponsesClient
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from spec_compliance.assessment.bridge import written_value
from spec_compliance.assessment.requirements import approve_demo, register_spec
from spec_compliance.assessment.review import (
    Action,
    CaseState,
    ReviewError,
    assess_case,
    cached_document,
    check_value,
    extractions,
    fold,
    with_review,
)
from spec_compliance.assessment.view import add_page_boxes
from spec_compliance.llm_fallback import (
    CombinedResult,
    DryRun,
    FallbackResult,
    Job,
    ModelConfig,
    ReplyStore,
    dry_run,
    dry_run_combined,
    run_combined,
    run_fallback,
)
from spec_compliance.llm_fallback.runner import NEEDS_PERSON
from spec_compliance.material_setup import wording
from spec_compliance.v3.extract import Extraction

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.routers.spec_cases import (
    Command,
    Configured,
    Env,
    ReviewIn,
    _guard,
    access,
    save_review,
)
from msa_backend.spec_cases import StoreError
from msa_backend.spec_password import PasswordGate

RESULT = "ai.json"
SUGGESTED = ("FILLED", "WARNED", "CHECKED")
IMPLAUSIBLE = "IMPLAUSIBLE_VALUE"
# Shown with its source, but what it is worth is open or is not a guarantee (ADR-049).
TO_CLASSIFY = ("BASIS_OPEN", "REFERENCE")
# Not shown as a doubt: it says nothing about the value, and every value has to be compared.
SILENT = ("RULES_NOT_READ", "RULES_ONLY")
MAX_CALLS = 2  # per run: the question, and once more if no answer is usable
# Declared origins that may be sent; everything except a shipped sample also needs consent.
MAY_BE_SENT = ("SYNTHETIC", "PUBLIC_PROXY", "UNVERIFIED")


@dataclass(frozen=True, slots=True)
class _Replies(ReplyStore):
    """The document's own replies, then those that ship with the samples (read only)."""

    shipped: Path | None = None

    def load(self, key: str) -> tuple[str | None, str]:
        text, problem = ReplyStore.load(self, key)
        if text is None and self.shipped is not None:
            return ReplyStore(self.shipped).load(key)
        return text, problem


class _NoProvider:
    def send(self, request: ProviderRequest) -> ProviderResponse:
        raise RuntimeError("replay mode never calls a provider")


class AiSettings(BaseSettings):
    """``MSA_SPEC_AI_*``. The API key comes from OPENAI_API_KEY and is never logged."""

    model_config = SettingsConfigDict(env_prefix="MSA_SPEC_AI_", extra="ignore", frozen=True)

    enabled: bool = False
    password_salt_hex: str = Field(default="", repr=False)
    password_scrypt_hex: str = Field(default="", repr=False)
    ledger: Path | None = None
    ledger_object: str = ""  # gs://bucket/object; used instead of ``ledger``, survives a restart
    model: str = "gpt-6-luna"
    api_url: str = OPENAI_URL  # another address only for a local test server
    # text: first design, only the items the rules left open. fields: second design (ADR-058),
    # every item, and the rules are the second opinion.
    design: Literal["text", "fields"] = "text"
    total_usd: Decimal = Field(default=Decimal("0.50"), gt=0, le=Decimal("4.50"))
    daily_usd: Decimal = Field(default=Decimal("0.10"), gt=0)
    visitor_daily_usd: Decimal = Field(default=Decimal("0.03"), gt=0)
    timeout_s: float = Field(default=80, gt=0, le=90)  # the site's proxy gives up at 100 s
    unlock_s: int = Field(default=3600, gt=0)
    max_failures: int = Field(default=5, gt=0)  # per visitor
    max_failures_all: int = Field(default=30, gt=0)  # a visitor can always get a new cookie
    lock_s: int = Field(default=900, gt=0)

    @property
    def complete(self) -> bool:
        return bool(
            self.enabled
            and self.password_salt_hex
            and self.password_scrypt_hex
            and (self.ledger or self.ledger_object)
        )

    @property
    def per_request_usd(self) -> Decimal:
        return min(self.visitor_daily_usd, self.daily_usd)


def _ledger(settings: AiSettings, live: bool) -> Ledger:
    if live and settings.ledger_object:
        return GcsLedger(settings.ledger_object)
    path = settings.ledger or Path(tempfile.mkdtemp(prefix="spec-ai-")) / "ledger.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteLedger(path)


class AiService:
    def __init__(
        self,
        settings: AiSettings,
        clock: Callable[[], float] = time.time,
        environ: Mapping[str, str] | None = None,
        replies: Path | None = None,
    ) -> None:
        self.settings, self.clock = settings, clock
        self.shipped = replies if replies is not None and replies.is_dir() else None
        environ = os.environ if environ is None else environ
        self.password = PasswordGate(
            "ai",
            settings.password_salt_hex,
            settings.password_scrypt_hex,
            clock,
            settings.unlock_s,
            settings.max_failures,
            settings.max_failures_all,
            settings.lock_s,
        )
        self._running = threading.BoundedSemaphore(2)
        self.gateway: LLMGateway | None = None
        key = environ.get("OPENAI_API_KEY", "")
        self.live = bool(key)
        if self.live and environ.get("K_SERVICE") and not settings.ledger_object:
            raise ValueError("on Cloud Run a live AI needs the durable ledger")
        if settings.complete and (key or self.shipped):
            self.gateway = LLMGateway(
                OpenAIResponsesClient(
                    key,
                    environ.get("OPENAI_PROJECT") or None,
                    timeout_s=settings.timeout_s,
                    base_url=settings.api_url,
                )
                if key
                else _NoProvider(),
                _ledger(settings, self.live),
                PriceTable.from_toml(default_price_table_path()),
                BudgetConfig(
                    global_lifetime_usd=settings.total_usd,
                    global_daily_usd=min(settings.daily_usd, settings.total_usd),
                    per_user_daily_usd=settings.visitor_daily_usd,
                    per_agent_daily_usd=settings.daily_usd,
                    per_request_max_usd=settings.per_request_usd,
                    max_output_tokens_cap=8000,
                    max_attempts=1,  # the visitor is waiting; they can try again
                ),
                environ=environ if key else {**environ, KILL_SWITCH_ENV: "1"},
            )

    # ------------------------------------------------------------------ password
    def unlocked(self, visitor: str) -> bool:
        return self.gateway is not None and self.password.until(visitor) is not None

    def status(self, visitor: str) -> dict[str, Any]:
        gw = self.gateway
        until = self.password.until(visitor)
        return {
            "configured": gw is not None,
            # live: may call the provider; replay: stored replies of the samples only
            "mode": None if gw is None else "live" if self.live else "replay",
            "available": gw is not None and not gw.kill_switch_active(),
            "unlocked": gw is not None and until is not None,
            "until": until,
            "blocked": self.password.blocked(visitor),
            "model": self.settings.model,
            "design": self.settings.design,
        }

    def unlock(self, visitor: str, password: str) -> None:
        if self.gateway is None:
            raise ApiError(503, "ai_not_configured", "The AI version is not available")
        self.password.unlock(visitor, password)

    def lock(self, visitor: str) -> None:
        self.password.lock(visitor)

    # ------------------------------------------------------------------ suggestions
    def _ready(self, visitor: str) -> LLMGateway:
        if not self.unlocked(visitor) or self.gateway is None:
            raise ApiError(403, "ai_locked", "Unlock the AI version first")
        return self.gateway

    def _need(self, gw: LLMGateway, job: Job, *more: Any) -> DryRun:
        look = dry_run_combined if self.settings.design == "fields" else dry_run
        return look(gw, [job], *more)

    def _ask(self, gw: LLMGateway, job: Job, *more: Any) -> FallbackResult:
        ask = run_combined if self.settings.design == "fields" else run_fallback
        return ask(gw, job, *more)

    def _config(self, visitor: str) -> ModelConfig:
        return ModelConfig(self.settings.model, user_id=f"visitor-{visitor[:16]}", agent="spec_web")

    def plan(self, env: Configured, visitor: str, case_id: str) -> dict[str, Any]:
        """What a run would send and cost at most, and the last result. Free."""
        gw = self._ready(visitor)
        env = env.pinned(case_id)
        job, _, state, origin = _job(env, case_id)
        nothing = {"open_items": 0, "calls": 0, "max_usd": 0, "refused": False, "result": None}
        nothing |= {"consent_required": False, "stored_sample": False}
        if origin.refused:
            return nothing | {"not_sent": "ORIGIN_NOT_APPROVED"}
        config = self._config(visitor)
        need = self._need(gw, job, env.register, config, self._replies(env, case_id))
        limit = usd_to_micro_ceil(self.settings.per_request_usd)
        if need.refused or need.reserve_micro_usd > limit:
            return nothing | {"not_sent": "TOO_LONG"}
        shipped = need.requests > 0 and self.shipped is not None and origin.sample
        if shipped and self.shipped is not None:
            store = ReplyStore(self.shipped)
            shipped = self._need(gw, job, env.register, config, store).requests == 0
        stored = _load(env, case_id, state)
        if stored is not None:
            stored = _previewed(env, case_id, state, stored)
            stored["again"] = self._again(gw, env, job, config, origin, stored)
        return {
            "open_items": need.open_items,
            "calls": need.requests,
            "max_usd": round(MAX_CALLS * need.reserve_micro_usd / 1e6, 4),
            "refused": False,
            "not_sent": need.not_sent[0] if need.not_sent else None,
            "consent_required": need.requests > 0 and not origin.sample,
            "stored_sample": shipped,  # shown if the model cannot answer now
            "result": stored,
        }

    def _again(
        self,
        gw: LLMGateway,
        env: Configured,
        job: Job,
        config: ModelConfig,
        origin: _Origin,
        result: Mapping[str, Any],
    ) -> dict[str, Any] | None:
        """What it takes to ask the model once more; None if it cannot be asked."""
        need = self._need(gw, job, env.register, config)
        if not self.live or need.requests == 0 or need.refused:
            return None
        return {
            "max_usd": round(MAX_CALLS * need.reserve_micro_usd / 1e6, 4),
            "consent_required": not origin.sample and not result.get("consent"),
        }

    def _replies(self, env: Configured, case_id: str) -> ReplyStore:
        """Live: only what this document was already answered. Replay: the shipped ones too."""
        folder = env.store.folder(case_id) / "replies"
        return ReplyStore(folder) if self.live else _Replies(folder, self.shipped)

    def run(
        self,
        env: Configured,
        visitor: str,
        case_id: str,
        expected_seq: int,
        actor: str = "",
        consent: bool = False,
        again: bool = False,
    ) -> dict[str, Any]:
        """``again``: ask the model anew although there is an answer. The new answer replaces the
        old one; items a person has decided keep the reading they were decided with. Without a
        usable new answer everything stays as it was."""
        gw = self._ready(visitor)
        if again and not self.live:
            raise ApiError(503, "ai_not_available", "Stored replies cannot be asked again")
        if not self._running.acquire(blocking=False):
            raise ApiError(503, "busy", "Other documents are being read; try again shortly")
        try:
            with env.store.locked(case_id):  # a second click waits and then finds the reply
                env = env.pinned(case_id)
                job, seq, state, origin = _job(env, case_id)
                if seq != expected_seq:
                    raise StoreError(409, "state_changed", "Someone changed this document")
                if origin.refused:
                    raise StoreError(
                        403, "ai_origin_not_approved", "This document may not be sent to the AI"
                    )
                folder = env.store.folder(case_id)
                config, own = self._config(visitor), self._replies(env, case_id)
                before = _load(env, case_id, state) if again else None
                # One agreement covers this document; a stored answer sends nothing.
                agreed = _consent(folder)
                sends = again or self._need(gw, job, env.register, config, own).requests > 0
                if (
                    self.live
                    and not origin.sample
                    and sends
                    and not (consent or (again and agreed))
                ):
                    raise StoreError(
                        403, "ai_consent_required", "Agree first that the text goes to the AI"
                    )
                kept = own
                if again:  # an empty place: the old answer is replaced only by a usable one
                    shutil.rmtree(folder / "again", ignore_errors=True)
                    own = ReplyStore(folder / "again")
                done = self._ask(gw, job, env.register, config, own)
                spent, stored_because = done.audit.actual_micro_usd, None
                if done.audit.source == "CALL" and _unusable(done):  # ask once more
                    own.path(str(done.audit.request_key)).unlink(missing_ok=True)
                    second = self._ask(gw, job, env.register, config, own)
                    spent += second.audit.actual_micro_usd
                    done = done if second.audit.problem else second
                problem = done.audit.problem or ("NO_USABLE_ANSWER" if _unusable(done) else "")
                if problem and again:
                    if done.audit.problem in ("BUDGET_EXCEEDED", "KILL_SWITCH_ACTIVE"):
                        raise ApiError(*_failure(done.audit.problem))
                    raise ApiError(502, "ai_again_failed", "No usable answer; the old one stays")
                if again:
                    key = str(done.audit.request_key)
                    text, _ = own.load(key)
                    if text is not None:
                        kept.save(key, text)
                if problem and self.live and origin.sample and self.shipped is not None:
                    stored = ReplyStore(self.shipped)
                    if self._need(gw, job, env.register, config, stored).requests == 0:
                        done = self._ask(gw, job, env.register, config, stored)
                        stored_because = problem
                if done.audit.problem:
                    raise ApiError(*_failure(done.audit.problem))
                result = _result(env, state, done, Path(job.doc.path))
                result["usd"] = round(spent / 1e6, 6)  # every call of this run
                result["stored_because"] = stored_because
                if self.live and not origin.sample:
                    now = {"actor": actor, "at": self.clock()}
                    result["consent"] = now if consent else agreed
                if before is not None:
                    _keep_decided(result, before, state)
                result["runs"] = 1 + (before.get("runs", 1) if before else 0)
                result["seq"] = _withdraw(env, case_id, state, done, actor)
                part = folder / f"{RESULT}.part"
                part.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
                part.replace(folder / RESULT)
                shown = _previewed(env, case_id, fold(env.store.events(case_id)), result)
                shown["again"] = self._again(gw, env, job, config, origin, shown)
                return shown
        finally:
            self._running.release()


def _consent(folder: Path) -> dict[str, Any] | None:
    """The agreement given for this document, also before its material was confirmed again."""
    path = folder / RESULT
    return json.loads(path.read_text("utf-8")).get("consent") if path.is_file() else None


def _keep_decided(result: dict[str, Any], before: Mapping[str, Any], state: CaseState) -> None:
    """A person decided with the reading on the screen; a new answer must not replace that."""
    old = {i["ctq_id"]: i for i in before["items"] if i["ctq_id"] in state.reviews}
    result["items"] = [old.get(i["ctq_id"], i) for i in result["items"]]
    result["images"] = {**before["images"], **result["images"]}


def _unusable(done: FallbackResult) -> bool:
    """The model found passages but left the values out, and nothing can be suggested (CA-093)."""
    items = done.audit.items
    read = (*SUGGESTED, *TO_CLASSIFY, "AGREED", "TWO_VALUES")
    return not any(i.result in read for i in items) and any(
        i.failed_check == "ANSWER_INCOMPLETE" for i in items
    )


def _withdraw(
    env: Configured, case_id: str, state: CaseState, done: FallbackResult, actor: str
) -> int:
    """Note in the history which values of the rules the AI did not confirm; call inside
    ``locked``. They decide nothing any more until a person has chosen. Returns the new state."""
    differ = {i.ctq_id for i in done.audit.items if i.result in ("TWO_VALUES", "RULES_ONLY")}
    # The latest answer counts, except for items a person has decided.
    decided = set(state.reviews)
    doubted = (state.doubted & decided) | (differ - decided)
    if doubted == state.doubted:
        return state.seq
    data: dict[str, Any] = {"doubted": sorted(doubted), "model": done.audit.model}
    data |= {"prompt_version": done.audit.prompt_version, "reply_sha256": done.audit.reply_sha256}
    events = env.store.events(case_id)
    env.store.append(case_id, events, "SECOND_READING", actor or "-", data)
    return state.seq + 1


def _failure(problem: str) -> tuple[int, str, str]:
    if problem == "BUDGET_EXCEEDED":
        return 429, "ai_budget", "The spending limit is reached"
    if problem == "KILL_SWITCH_ACTIVE":
        return 503, "ai_not_available", "The AI version is switched off"
    return 502, "ai_failed", "The AI gave no usable answer; nothing was changed"


@dataclass(frozen=True, slots=True)
class _Origin:
    sample: bool  # shipped with the service
    refused: bool


def _job(env: Configured, case_id: str) -> tuple[Job, int, CaseState, _Origin]:
    events = env.store.events(case_id)
    state = fold(events)
    if state.choice is None or state.confirmed_at is None:
        raise ReviewError("MATERIAL_NOT_CONFIRMED", "confirm the material first")
    if state.sign_off is not None:
        raise ReviewError("SIGNED_OFF", "the document is signed off")
    path = env.store.source(case_id, events)
    query, found = extractions(path, env.register, state.choice)
    data = events[0]["data"]
    origin = _Origin(data.get("sample") in env.samples, data["data_origin"] not in MAY_BE_SENT)
    return Job(cached_document(path), query, found), state.seq, state, origin


def _reading(
    env: Configured,
    genre: str,
    req: Any,
    ext: Extraction,
    result: str,
    warnings: Sequence[tuple[str, str]],
) -> dict[str, Any] | None:
    """One value as a person can take it over, or None if it cannot be compared or cited."""
    plain = replace(ext, authority="MEASURED" if genre == "COA_OR_CERT" else "GUARANTEED")
    text = req and written_value(plain, req.unit.value if req.unit else None)
    where = ext.citation.where if ext.citation else {}
    page = next(iter(where.get("pages") or []), None)
    cell = next((str(x) for x in where.get("cells") or []), None)
    if req is None or not text or (page is None and cell is None):
        return None
    may_be_spec = result == "BASIS_OPEN"
    try:
        check_value(
            req,
            genre,
            text,
            env.register,
            # Shown with a warning that a person has to confirm (ADR-053).
            implausible_ok=IMPLAUSIBLE in {code for code, _ in warnings},
            supplier_spec=may_be_spec,
        )
    except ReviewError as why:
        # Worth showing although it cannot be compared: it may still be a reference.
        if result not in TO_CLASSIFY or why.code not in (
            "POINT_IS_NOT_A_GUARANTEE",
            "POINT_HAS_NO_TOLERANCE",
        ):
            return None
        may_be_spec = False
    out = {"result": result, "may_be_spec": may_be_spec, "value": text, "page": page}
    return out | {"cell": cell, "quote": ext.citation.quote if ext.citation else None}


def _kind(ext: Extraction, genre: str) -> str:
    """What a value of the rules needs from a person, in the words of the AI's results."""
    point = ext.value is not None and ext.value.get("comparator") == "POINT"
    bare = "BASIS_OPEN" if point and genre != "COA_OR_CERT" else "CHECKED"
    return NEEDS_PERSON.get(str(ext.authority), bare)


def _said(answer: Mapping[str, Any]) -> str | None:
    """The value in the words of the answer; the second design names each number."""
    if answer.get("value_text"):
        return str(answer["value_text"])
    numbers = [str(v["text"]).lstrip("+-±") for v in (answer.get("values") or [])[1:]]
    first = next((str(v["text"]) for v in answer.get("values") or []), "")
    kind = answer.get("kind")
    if not first:
        return None
    if kind == "MIN":
        text = f"≥ {first}"
    elif kind == "MAX":
        text = f"≤ {first}"
    elif kind == "NOMINAL_TOLERANCE" and len(numbers) == 1:
        text = f"{first} ± {numbers[0]}"
    elif kind == "NOMINAL_TOLERANCE" and len(numbers) == 2:  # asked for as minus, then plus
        text = f"{first} (-{numbers[0]} / +{numbers[1]})"
    else:
        text = " ~ ".join([first, *numbers])
    return f"{text} {answer.get('unit_text') or ''}".strip()


def _result(env: Configured, state: CaseState, done: FallbackResult, path: Path) -> dict[str, Any]:
    assert state.choice is not None and state.confirmed_at is not None
    c, at = state.choice, state.confirmed_at
    reqs = {
        r.parameter: r
        for r in approve_demo(register_spec(env.register, c.family, c.variant, at), at)
    }
    both = done.both if isinstance(done, CombinedResult) else {}
    read = {e.ctq_id: e for e in done.extractions}
    items: list[dict[str, Any]] = []
    for item in done.audit.items:
        req = reqs.get(item.ctq_id)
        said = item.answer or {}
        shown = [w for w in item.warnings if w[0] not in SILENT]
        warnings = [{"code": code, "detail": detail} for code, detail in shown]
        check = item.failed_check
        # Part of every result: the words of the document the answer rests on (second design only).
        words: dict[str, Any] = {
            "ctq_id": item.ctq_id,
            "name": said.get("name_text"),
            "limit": said.get("limit_text"),
            "worth": said.get("worth_text"),
            "condition": said.get("condition_text"),
        }
        # Each kind of result below writes its whole output in one place. A value from
        # ``_reading`` brings its own "result" and "quote".

        if item.result == "TWO_VALUES":  # the rules and the AI differ: a person sees both
            rules, model = both[item.ctq_id]
            by_rules = _reading(env, c.genre, req, rules, _kind(rules, c.genre), [])
            if by_rules is None:
                by_rules = {"result": "REJECTED", "quote": rules.citation and rules.citation.quote}
            kind = _kind(model, c.genre)
            if kind == "CHECKED" and shown:
                kind = "WARNED"
            by_ai = _reading(env, c.genre, req, model, kind, shown)
            if by_ai is None:
                by_ai = {"result": "REJECTED", "quote": model.citation and model.citation.quote}
            readings = [
                by_rules | {"by": "RULES", "warnings": []},
                by_ai | {"by": "AI", "warnings": warnings},
            ]
            out: dict[str, Any] = {
                "result": "TWO_VALUES",
                "check": check,
                "warnings": [],
                "quote": None,
            }
            items.append(words | out | {"readings": readings})

        elif item.result == "AGREED":
            # Read twice alike. A promise is judged as the rules read it; anything else is not.
            ext = read[item.ctq_id]
            kind = _kind(ext, c.genre)
            value = None
            if kind in TO_CLASSIFY:
                value = _reading(env, c.genre, req, ext, kind, shown)
            if value is None:
                value = {"result": "AGREED", "quote": ext.citation and ext.citation.quote}
            items.append(words | {"check": check, "warnings": warnings} | value)

        elif item.result == "RULES_ONLY":  # the AI does not confirm what the rules read
            ext = done.suggestions[item.ctq_id]
            value = _reading(env, c.genre, req, ext, _kind(ext, c.genre), [])
            if value is None:
                check = "RULES_ONLY"
                value = {"result": "REJECTED", "quote": ext.citation and ext.citation.quote}
            items.append(words | {"check": check, "warnings": [], "by": "RULES"} | value)

        elif item.result in SUGGESTED + TO_CLASSIFY:
            ext = done.suggestions[item.ctq_id]
            value = _reading(env, c.genre, req, ext, item.result, item.warnings)
            if value is not None:
                items.append(words | {"check": check, "warnings": warnings} | value)
            else:
                out = {"result": "REJECTED", "check": "NOT_COMPARABLE", "warnings": []}
                items.append(words | out | {"quote": said.get("quote"), "said": _said(said)})

        elif item.result == "AS_WRITTEN":  # text and place only: a person types the value
            assert item.source is not None
            where = item.source["where"]
            out = {"result": "AS_WRITTEN", "check": check, "warnings": warnings}
            out |= {"quote": item.source["quote"], "said": _said(said)}
            out["page"] = next(iter(where.get("pages") or []), None)
            out["cell"] = next((str(x) for x in where.get("cells") or []), None)
            items.append(words | out)

        else:  # no value: refused, not stated, unclear or no answer
            out = {"result": item.result, "check": check, "warnings": warnings}
            out["quote"] = said.get("quote")
            if item.result == "REJECTED":
                out["said"] = _said(said)
            items.append(words | out)

    # The same marking on the page image as for a citation of the rules.
    placed = [x for i in items for x in (i, *i.get("readings", [])) if x.get("page")]
    cited: list[dict[str, Any]] = [{"pages": [x["page"]], "quote": x["quote"]} for x in placed]
    images = add_page_boxes(path, [{"extraction": {"citation": c}} for c in cited])
    for number, image in images.items():
        image["src"] = f"{env.base}/cases/{path.parent.name}/pages/{number}.png"
    for x in items:
        x["box"] = None
    for x, citation in zip(placed, cited, strict=True):
        x["box"] = citation.get("box")
    return {
        "source": done.audit.source,  # CALL: just now; STORE: an earlier reply, no cost
        "images": images,
        "confirmed_at": at.isoformat(),
        "model": done.audit.model,
        "design": "fields" if isinstance(done, CombinedResult) else "text",
        "prompt_version": done.audit.prompt_version,
        "reply_sha256": done.audit.reply_sha256,
        "attempt_id": done.audit.attempt_id,
        "usd": round(done.audit.actual_micro_usd / 1e6, 6),
        "items": items,
    }


def _previewed(
    env: Configured, case_id: str, state: CaseState, result: dict[str, Any]
) -> dict[str, Any]:
    """Each value with what the rules would decide if a person took it over as a specification.

    The page shows it after the person has compared the value with the document. It is worked
    out by the same rules as the later decision and is not stored."""
    events = env.store.events(case_id)
    path, at = env.store.source(case_id, events), datetime.now(UTC)
    origin = DataOrigin(events[0]["data"]["data_origin"])

    def add(ctq_id: str, item: dict[str, Any]) -> dict[str, Any]:
        if not item.get("value") or (item["result"] in TO_CLASSIFY and not item["may_be_spec"]):
            return item
        taken = {k: item[k] for k in ("value", "page", "cell")}
        taken |= {"ctq_id": ctq_id, "action": Action.CORRECT.value, "reason": "preview"}
        after = assess_case(
            case_id, path, env.register, with_review(state, taken, "preview", at), origin
        )
        found = next(f for f in after.findings if f.ctq_id == ctq_id)
        return item | {"preview": {"outcome": found.outcome.value, "reason": found.reason}}

    items = []
    for item in result["items"]:
        new = add(item["ctq_id"], item)
        if item.get("readings"):
            new = new | {"readings": [add(item["ctq_id"], r) for r in item["readings"]]}
        items.append(new)
    return result | {"items": items}


def _load(env: Configured, case_id: str, state: CaseState) -> dict[str, Any] | None:
    """The stored result, unless the material was confirmed again since."""
    path = env.store.folder(case_id) / RESULT
    if not path.is_file() or state.confirmed_at is None:
        return None
    result: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return result if result["confirmed_at"] == state.confirmed_at.isoformat() else None


# ------------------------------------------------------------------------------- routes


def _service(request: Request) -> AiService:
    service: AiService = request.app.state.spec_ai
    return service


def _visitor(env: Env) -> str:
    return env.store.root.parent.name  # the hash of the visitor's cookie


Ai = Annotated[AiService, Depends(_service)]
Visitor = Annotated[str, Depends(_visitor)]
ai_router = APIRouter(prefix="/spec", tags=["spec-ai"], dependencies=[Depends(access)])


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=200, repr=False)


class RunIn(Command):
    consent: bool = False  # the text of the visitor's own document may go to the AI
    again: bool = False  # ask the model anew, at a new cost


class AcceptIn(Command):
    ctq_id: str = Field(max_length=64)
    reason: str = Field(max_length=500)
    confirmed_warnings: list[Annotated[str, Field(max_length=64)]] = Field(
        default_factory=list, max_length=20
    )
    # Needed if the document does not say what the value is worth.
    basis: Literal["SUPPLIER_SPEC", "REFERENCE"] | None = None
    # Needed if the rules and the AI read different values: which one is right.
    reading: Literal["RULES", "AI"] | None = None
    # The value is read right, but only partly meets the requirement (ADR-062, ADR-063).
    decision: Literal["MET", "NOT_MET", "ASK_SUPPLIER"] | None = None


@ai_router.get("/ai")
def ai_status(ai: Ai, visitor: Visitor) -> dict[str, Any]:
    return ai.status(visitor)


@ai_router.post("/ai/unlock")
def ai_unlock(ai: Ai, visitor: Visitor, body: PasswordIn) -> dict[str, Any]:
    ai.unlock(visitor, body.password)
    return ai.status(visitor)


@ai_router.post("/ai/lock")
def ai_lock(ai: Ai, visitor: Visitor) -> dict[str, Any]:
    ai.lock(visitor)
    return ai.status(visitor)


@ai_router.get("/cases/{case_id}/ai")
def ai_plan(env: Env, ai: Ai, visitor: Visitor, case_id: str) -> dict[str, Any]:
    return _guard(lambda: ai.plan(env, visitor, case_id))


@ai_router.post("/cases/{case_id}/ai")
def ai_run(env: Env, ai: Ai, visitor: Visitor, case_id: str, body: RunIn) -> dict[str, Any]:
    return _guard(
        lambda: ai.run(
            env, visitor, case_id, body.expected_seq, body.actor, body.consent, body.again
        )
    )


@ai_router.post("/cases/{case_id}/ai/accept")
def ai_accept(env: Env, case_id: str, body: AcceptIn) -> dict[str, Any]:
    """A person takes over one checked suggestion. The value comes from the stored result, so
    the history cannot call something an AI suggestion that was not one."""

    def find() -> tuple[dict[str, Any], dict[str, Any]]:
        result = _load(env, case_id, fold(env.store.events(case_id)))
        item = next(
            (i for i in (result or {}).get("items", []) if i["ctq_id"] == body.ctq_id), None
        )
        if item is not None and item.get("readings"):
            if body.reading is None:
                raise StoreError(409, "ai_reading_required", "Say which of the two values is right")
            item = next(r for r in item["readings"] if r["by"] == body.reading)
        elif body.reading is not None:
            raise StoreError(409, "ai_reading_required", "There is only one reading of this item")
        if result is None or item is None or not item.get("value"):
            raise StoreError(
                404, "ai_no_suggestion", "There is no checked suggestion for this item"
            )
        allowed: tuple[str | None, ...] = (None,)
        if item["result"] in TO_CLASSIFY:
            allowed = ("SUPPLIER_SPEC", "REFERENCE") if item["may_be_spec"] else ("REFERENCE",)
        if body.basis not in allowed:
            raise StoreError(409, "ai_basis_required", "Say what this value is worth")
        if body.basis == "REFERENCE" and body.decision is not None:
            raise StoreError(409, "ai_decision_not_allowed", "A reference value decides nothing")
        if body.basis == "REFERENCE":  # nothing is decided with it, so there is nothing to confirm
            return result, item
        if {w["code"] for w in item["warnings"]} != set(body.confirmed_warnings):
            raise StoreError(
                409, "ai_warnings_not_confirmed", "Confirm the warnings shown for this item"
            )
        return result, item

    result, item = _guard(find)
    # A reference value is no evidence: the item stays open and the supplier is asked.
    ask = body.basis == "REFERENCE" or body.decision == "ASK_SUPPLIER"
    review = ReviewIn(
        actor=body.actor,
        expected_seq=body.expected_seq,
        ctq_id=body.ctq_id,
        action=Action.ASK_SUPPLIER if ask else Action.CORRECT,
        reason=body.reason,
        value=None if ask else item["value"],
        meets={"MET": True, "NOT_MET": False}.get(body.decision or ""),
        page=None if ask else item["page"],
        cell=None if ask else item["cell"],
        implausible_ok=not ask and IMPLAUSIBLE in body.confirmed_warnings,
    )
    keys = ("model", "prompt_version", "reply_sha256", "attempt_id")
    by_rules = item.get("by") == "RULES"  # a person chose it although the AI did not confirm it
    origin: dict[str, Any] = {"kind": "RULES_READING" if by_rules else "AI_SUGGESTION"}
    origin |= {k: result[k] for k in keys}
    origin["confirmed_warnings"] = sorted(body.confirmed_warnings)
    if body.basis:
        origin["basis"] = body.basis
    if body.basis or ask:  # what the person saw, because the review itself may hold no value
        origin |= {"shown_value": item["value"], "quote": item["quote"]}
    if consent := result.get("consent"):
        origin["consent"] = consent
    saved = save_review(env, case_id, review, origin)
    if not (ask or by_rules) and env.learn is not None and (choice := saved["choice"]):
        # The name used here may help the rules next time; the administrator decides (ADR-046).
        path = env.store.source(case_id, env.store.events(case_id))
        quote = str(item["quote"])
        if name := wording(cached_document(path).rows, quote, item["value"]):
            env.learn(choice["family"], body.ctq_id, name, saved["file"], quote)
    return saved
