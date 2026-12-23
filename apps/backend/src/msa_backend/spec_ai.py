"""AI-assisted version of the SPEC website: password, spending limits, suggestions (ADR-040).

The model only proposes values for items the rules could not read. The program checks each
proposal against the document: it refuses what is not written there and warns where the meaning
is in doubt. A person must accept a proposal, and confirm its warnings one by one by name; then
the rule engine decides. A suggestion therefore never changes a result by itself.

Off by default. It needs ``MSA_SPEC_AI_ENABLED`` and a password verifier. With an API key and
the LLM kill switch off it is "live". Without a key it is "replay": it can only show the stored
replies that ship with the samples, and never calls a provider. In live mode a sample is asked
again; its stored reply is shown only if the model gives no usable answer, and is marked.

A visitor's own document is sent only after the visitor agreed to that for this document
(ADR-043); its origin is not known (ADR-041). On Cloud Run the spend ledger must be durable, or
a restart would reset the limits. The password state is kept in memory for one instance.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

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
    cached_document,
    check_value,
    extractions,
    fold,
)
from spec_compliance.assessment.view import add_page_boxes
from spec_compliance.llm_fallback import (
    FallbackResult,
    Job,
    ModelConfig,
    ReplyStore,
    dry_run,
    run_fallback,
)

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

SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}  # the same as the Control Tower's Copilot
RESULT = "ai.json"
SUGGESTED = ("FILLED", "WARNED")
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
        self._lock = threading.Lock()
        self._hashing = threading.BoundedSemaphore(1)  # scrypt needs 16 MB
        self._running = threading.BoundedSemaphore(2)
        self._until: dict[str, float] = {}
        self._failed: dict[str, deque[float]] = {}
        self._failed_all: deque[float] = deque()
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
    def _recent(self, times: deque[float]) -> int:
        while times and self.clock() - times[0] > self.settings.lock_s:
            times.popleft()
        return len(times)

    def _blocked(self, visitor: str) -> bool:
        own = self._failed.get(visitor)
        return (
            own is not None and self._recent(own) >= self.settings.max_failures
        ) or self._recent(self._failed_all) >= self.settings.max_failures_all

    def unlocked(self, visitor: str) -> bool:
        with self._lock:
            return self.gateway is not None and self._until.get(visitor, 0) > self.clock()

    def status(self, visitor: str) -> dict[str, Any]:
        gw = self.gateway
        with self._lock:
            until = self._until.get(visitor, 0)
            blocked = self._blocked(visitor)
        return {
            "configured": gw is not None,
            # live: may call the provider; replay: stored replies of the samples only
            "mode": None if gw is None else "live" if self.live else "replay",
            "available": gw is not None and not gw.kill_switch_active(),
            "unlocked": gw is not None and until > self.clock(),
            "until": until if until > self.clock() else None,
            "blocked": blocked,
            "model": self.settings.model,
        }

    def unlock(self, visitor: str, password: str) -> None:
        if self.gateway is None:
            raise ApiError(503, "ai_not_configured", "The AI version is not available")
        with self._hashing:  # one at a time, so parallel guesses cannot pass the counter
            with self._lock:
                if self._blocked(visitor):
                    raise ApiError(423, "ai_blocked", "Too many wrong passwords; try later")
            salt = bytes.fromhex(self.settings.password_salt_hex)
            got = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
            right = hmac.compare_digest(got.hex(), self.settings.password_scrypt_hex.lower())
            with self._lock:
                now = self.clock()
                if not right:
                    self._failed.setdefault(visitor, deque()).append(now)
                    self._failed_all.append(now)
                    raise ApiError(401, "ai_wrong_password", "The password is not correct")
                self._until = {k: v for k, v in self._until.items() if v > now}
                self._failed = {k: v for k, v in self._failed.items() if self._recent(v)}
                self._until[visitor] = now + self.settings.unlock_s
                self._failed.pop(visitor, None)

    def lock(self, visitor: str) -> None:
        with self._lock:
            self._until.pop(visitor, None)

    # ------------------------------------------------------------------ suggestions
    def _ready(self, visitor: str) -> LLMGateway:
        if not self.unlocked(visitor) or self.gateway is None:
            raise ApiError(403, "ai_locked", "Unlock the AI version first")
        return self.gateway

    def _config(self, visitor: str) -> ModelConfig:
        return ModelConfig(self.settings.model, user_id=f"visitor-{visitor[:16]}", agent="spec_web")

    def plan(self, env: Configured, visitor: str, case_id: str) -> dict[str, Any]:
        """What a run would send and cost at most, and the last result. Free."""
        gw = self._ready(visitor)
        job, _, state, origin = _job(env, case_id)
        nothing = {"open_items": 0, "calls": 0, "max_usd": 0, "refused": False, "result": None}
        nothing |= {"consent_required": False, "stored_sample": False}
        if origin.refused:
            return nothing | {"not_sent": "ORIGIN_NOT_APPROVED"}
        config = self._config(visitor)
        need = dry_run(gw, [job], env.register, config, self._replies(env, case_id))
        limit = usd_to_micro_ceil(self.settings.per_request_usd)
        if need.refused or need.reserve_micro_usd > limit:
            return nothing | {"not_sent": "TOO_LONG"}
        shipped = need.requests > 0 and self.shipped is not None and origin.sample
        if shipped and self.shipped is not None:
            store = ReplyStore(self.shipped)
            shipped = dry_run(gw, [job], env.register, config, store).requests == 0
        return {
            "open_items": need.open_items,
            "calls": need.requests,
            "max_usd": round(MAX_CALLS * need.reserve_micro_usd / 1e6, 4),
            "refused": False,
            "not_sent": need.not_sent[0] if need.not_sent else None,
            "consent_required": need.requests > 0 and not origin.sample,
            "stored_sample": shipped,  # shown if the model cannot answer now
            "result": _load(env, case_id, state),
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
    ) -> dict[str, Any]:
        gw = self._ready(visitor)
        if not self._running.acquire(blocking=False):
            raise ApiError(503, "busy", "Other documents are being read; try again shortly")
        try:
            with env.store.locked(case_id):  # a second click waits and then finds the reply
                job, seq, state, origin = _job(env, case_id)
                if seq != expected_seq:
                    raise StoreError(409, "state_changed", "Someone changed this document")
                if origin.refused:
                    raise StoreError(
                        403, "ai_origin_not_approved", "This document may not be sent to the AI"
                    )
                if self.live and not origin.sample and not consent:
                    raise StoreError(
                        403, "ai_consent_required", "Agree first that the text goes to the AI"
                    )
                folder = env.store.folder(case_id)
                config, own = self._config(visitor), self._replies(env, case_id)
                done = run_fallback(gw, job, env.register, config, own)
                spent, stored_because = done.audit.actual_micro_usd, None
                if done.audit.source == "CALL" and _unusable(done):  # ask once more
                    own.path(str(done.audit.request_key)).unlink(missing_ok=True)
                    second = run_fallback(gw, job, env.register, config, own)
                    spent += second.audit.actual_micro_usd
                    done = done if second.audit.problem else second
                problem = done.audit.problem or ("NO_USABLE_ANSWER" if _unusable(done) else "")
                if problem and self.live and origin.sample and self.shipped is not None:
                    stored = ReplyStore(self.shipped)
                    if dry_run(gw, [job], env.register, config, stored).requests == 0:
                        done = run_fallback(gw, job, env.register, config, stored)
                        stored_because = problem
                if done.audit.problem:
                    raise ApiError(*_failure(done.audit.problem))
                result = _result(env, state, done, Path(job.doc.path))
                result["usd"] = round(spent / 1e6, 6)  # every call of this run
                result["stored_because"] = stored_because
                if self.live and not origin.sample:
                    result["consent"] = {"actor": actor, "at": self.clock()}
                part = folder / f"{RESULT}.part"
                part.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
                part.replace(folder / RESULT)
                return result
        finally:
            self._running.release()


def _unusable(done: FallbackResult) -> bool:
    """The model found passages but left the values out, and nothing can be suggested (CA-093)."""
    return not done.suggestions and any(
        i.failed_check == "ANSWER_INCOMPLETE" for i in done.audit.items
    )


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


def _result(env: Configured, state: CaseState, done: Any, path: Path) -> dict[str, Any]:
    assert state.choice is not None and state.confirmed_at is not None
    c, at = state.choice, state.confirmed_at
    reqs = {
        r.parameter: r
        for r in approve_demo(register_spec(env.register, c.family, c.variant, at), at)
    }
    items = []
    for item in done.audit.items:
        out: dict[str, Any] = {
            "ctq_id": item.ctq_id,
            "result": item.result,
            "check": item.failed_check,
            "warnings": [{"code": code, "detail": detail} for code, detail in item.warnings],
        }
        said = item.answer or {}
        out["quote"] = said.get("quote")
        if item.result in SUGGESTED:
            ext, req = done.suggestions[item.ctq_id], reqs.get(item.ctq_id)
            text = req and written_value(ext, req.unit.value if req.unit else None)
            where = ext.citation.where if ext.citation else {}
            page = next(iter(where.get("pages") or []), None)
            cell = next((str(x) for x in where.get("cells") or []), None)
            try:
                if req is None or not text or (page is None and cell is None):
                    raise ReviewError("NO_FORM", "")
                check_value(req, c.genre, text, implausible_ok=False)
            except ReviewError:
                out |= {"result": "REJECTED", "check": "NOT_COMPARABLE", "warnings": []}
                out["said"] = said.get("value_text")
            else:
                out |= {"value": text, "page": page, "cell": cell}
                out["quote"] = ext.citation.quote if ext.citation else None
        elif item.result == "REJECTED":
            out["said"] = said.get("value_text")
        items.append(out)
    # The same marking on the page image as for a citation of the rules.
    cited = {
        i["ctq_id"]: {"pages": [i["page"]], "quote": i["quote"]} for i in items if i.get("page")
    }
    images = add_page_boxes(path, [{"extraction": {"citation": c}} for c in cited.values()])
    for number, image in images.items():
        image["src"] = f"{env.base}/cases/{path.parent.name}/pages/{number}.png"
    for i in items:
        i["box"] = cited.get(i["ctq_id"], {}).get("box")
    return {
        "source": done.audit.source,  # CALL: just now; STORE: an earlier reply, no cost
        "images": images,
        "confirmed_at": at.isoformat(),
        "model": done.audit.model,
        "prompt_version": done.audit.prompt_version,
        "reply_sha256": done.audit.reply_sha256,
        "attempt_id": done.audit.attempt_id,
        "usd": round(done.audit.actual_micro_usd / 1e6, 6),
        "items": items,
    }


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


class AcceptIn(Command):
    ctq_id: str = Field(max_length=64)
    reason: str = Field(max_length=500)
    confirmed_warnings: list[Annotated[str, Field(max_length=64)]] = Field(
        default_factory=list, max_length=20
    )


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
        lambda: ai.run(env, visitor, case_id, body.expected_seq, body.actor, body.consent)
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
        if result is None or item is None or item["result"] not in SUGGESTED:
            raise StoreError(
                404, "ai_no_suggestion", "There is no checked suggestion for this item"
            )
        if {w["code"] for w in item["warnings"]} != set(body.confirmed_warnings):
            raise StoreError(
                409, "ai_warnings_not_confirmed", "Confirm the warnings shown for this item"
            )
        return result, item

    result, item = _guard(find)
    review = ReviewIn(
        actor=body.actor,
        expected_seq=body.expected_seq,
        ctq_id=body.ctq_id,
        action=Action.CORRECT,
        reason=body.reason,
        value=item["value"],
        page=item["page"],
        cell=item["cell"],
    )
    keys = ("model", "prompt_version", "reply_sha256", "attempt_id")
    origin = {"kind": "AI_SUGGESTION", **{k: result[k] for k in keys}}
    origin["confirmed_warnings"] = sorted(body.confirmed_warnings)
    if consent := result.get("consent"):
        origin["consent"] = consent
    return save_review(env, case_id, review, origin)
