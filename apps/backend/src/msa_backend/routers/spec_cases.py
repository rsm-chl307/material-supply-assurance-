"""SPEC review API (MVP steps 7-8): upload, confirm material, review, sign off.

There is no authentication yet. By default the routes work only when explicitly configured and
only for requests from this computer. ``msa_backend.spec_web`` replaces that access rule by one
private, temporary workspace per website visitor (``app.state.spec_access``). The routes write
review records, never the authoritative tables.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Any
from urllib.parse import urlsplit

import pdfplumber
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.bridge import SUPPLIER_GENRES, Assessment
from spec_compliance.assessment.review import (
    Action,
    CaseState,
    Choice,
    ReviewError,
    allowed_actions,
    assess_case,
    cached_document,
    check_choice,
    check_judgement,
    fold,
    open_items,
    review_data,
    sign_off_data,
    with_review,
)
from spec_compliance.assessment.view import add_page_boxes, finding_views, save_page_image
from spec_compliance.v3.material import detect_material
from spec_compliance.v3.register import load_register

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.spec_cases import (
    MAX_PAGES,
    MAX_UPLOAD_BYTES,
    CaseStore,
    StoreError,
    check_archive,
    check_upload,
)

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]"})
LOCAL_CLIENTS = frozenset({"127.0.0.1", "::1"})
_SHA256 = re.compile(r"[0-9a-f]{64}")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


def local_only(request: Request) -> None:
    """Refuse other computers, foreign host names (DNS rebinding) and other web origins."""
    host = request.headers.get("host", "")
    client = request.client.host if request.client else ""
    origin = request.headers.get("origin")
    if client not in LOCAL_CLIENTS or urlsplit(f"//{host}").hostname not in {
        h.strip("[]") for h in LOCAL_HOSTS
    }:
        raise ApiError(403, "local_only", "This page works only on this computer")
    if origin is not None and urlsplit(origin).netloc != host:
        raise ApiError(403, "local_only", "Requests from other websites are refused")


@dataclass(frozen=True, slots=True)
class Sample:
    """A SYNTHETIC document that ships with the service, with the choice a user would confirm."""

    path: Path
    choice: Choice
    group: str = "basic"  # basic: rules version only; standard: both versions
    # Other documents than SYNTHETIC ones only on this computer (``spec_web.load_samples``).
    origin: str = "SYNTHETIC"


@dataclass(frozen=True, slots=True)
class Configured:
    """What one request may use: whose documents, which limits, which register."""

    store: CaseStore
    register: Path
    four_eyes: bool = True
    base: str = "/spec"
    max_bytes: int = MAX_UPLOAD_BYTES
    max_pages: int = MAX_PAGES
    samples: Mapping[str, Sample] = field(default_factory=dict)
    before_upload: Callable[[int], None] | None = None  # raises when no more room
    probe: Callable[[Path], None] | None = None  # trial read of an untrusted file
    # Only with material settings (ADR-046): what the administrator learns from the reviews.
    signed: Callable[[str, CaseState, Assessment], None] | None = None  # file SHA-256, ...
    learn: Callable[[str, str, str, str, str], None] | None = None  # material, item, name, ...
    snapshots: Path | None = None  # <SHA-256>.json of every material setting ever used
    room: Callable[[int], None] | None = None  # raises when the files are too large in all
    admin: Any = None  # AdminService: the settings this visitor may see or change
    setup: Any = None  # SetupService
    may_ask_ai: bool = True  # for a new material; with accounts only after signing in

    def pinned(self, case_id: str) -> Configured:
        """The same access with the material settings this document was confirmed with."""
        sha = fold(self.store.events(case_id)).register
        if sha is None or self.snapshots is None:
            return self
        path = self.snapshots / f"{sha}.json"
        if not _SHA256.fullmatch(sha) or not path.is_file():
            raise StoreError(500, "settings_missing", "The settings of this review are missing")
        return replace(self, register=path)


def local_access(request: Request, _: Response) -> Configured:
    local_only(request)
    settings = request.app.state.settings
    if settings.spec_data_dir is None or settings.spec_register is None:
        raise ApiError(503, "spec_review_disabled", "The SPEC review is not configured")
    return Configured(CaseStore(settings.spec_data_dir), settings.spec_register, settings.four_eyes)


def access(request: Request, response: Response) -> Configured:
    """Every route depends on this; without an explicit rule only this computer is served."""
    rule = getattr(request.app.state, "spec_access", None) or local_access
    env: Configured = rule(request, response)
    return env


Env = Annotated[Configured, Depends(access)]
# The router-level dependency also protects a future route that forgets to ask for ``Env``.
router = APIRouter(prefix="/spec", tags=["spec-review"], dependencies=[Depends(access)])


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: Name
    expected_seq: int = Field(ge=1)  # the state the user was looking at


class MaterialIn(Command):
    family: str = Field(max_length=64)
    variant: str = Field(max_length=64)
    genre: str = Field(max_length=64)
    product: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
    lot: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    product_missing_ok: bool = False
    supplier: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None


class ReviewIn(Command):
    ctq_id: str = Field(max_length=64)
    action: Action
    reason: str = Field(max_length=500)
    value: str | None = Field(default=None, max_length=80)
    meets: bool | None = None
    page: int | None = None
    cell: str | None = Field(default=None, max_length=60)
    implausible_ok: bool = False


def _guard[T](call: Callable[[], T]) -> T:
    try:
        return call()
    except StoreError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    except ReviewError as exc:
        status = 409 if exc.code in ("SIGNED_OFF", "OPEN_ITEMS", "FOUR_EYES") else 422
        raise ApiError(status, exc.code.lower(), str(exc)) from exc


def trial_families(register: Path) -> frozenset[str]:
    """Materials where every reading needs a person (ADR-046)."""
    families = json.loads(register.read_text("utf-8"))["families"]
    return frozenset(k for k, f in families.items() if f.get("trial"))


def ready_samples(env: Configured) -> dict[str, Sample]:
    """The examples whose material is set up."""
    families = load_register(env.register)
    return {
        k: s
        for k, s in env.samples.items()
        if s.choice.family in families and s.choice.variant in families[s.choice.family].variants
    }


def _summary(case_id: str, events: list[dict[str, Any]], state: CaseState) -> dict[str, Any]:
    data = events[0]["data"]
    return {
        "case_id": case_id,
        "file": data["filename"],
        "data_origin": data["data_origin"],
        "uploaded_at": events[0]["at"],
        "status": state.status,
        "seq": state.seq,
        "choice": state.choice.as_dict() if state.choice else None,
        "sign_off": state.sign_off,
    }


def _detail(env: Configured, case_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    env = env.pinned(case_id)
    state = fold(events)
    data = events[0]["data"]
    sample = env.samples.get(data.get("sample", ""))
    out = _summary(case_id, events, state) | {
        "pages": data["pages"],
        "text_layer": data["text_layer"],
        "material_guess": data["material_guess"],
        "suggested": sample.choice.as_dict() if sample else None,
        "confirmed_by": state.confirmed_by,
        "reviews": state.reviews,
        "outcome": None,
        "findings": [],
        "images": {},
        "open_items": [],
    }
    if state.choice is None:
        return out
    path = env.store.source(case_id, events)
    result = _assess(env, case_id, path, events, state)
    findings = finding_views(result, env.register, state.choice.variant)
    for f in findings:
        f["actions"] = [
            a.value
            for a in allowed_actions(result, f["ctq_id"], attestation=f["kind"] == "ATTESTATION")
        ]
    images = add_page_boxes(path, findings)
    for number, image in images.items():
        image["src"] = f"{env.base}/cases/{case_id}/pages/{number}.png"
    return out | {
        "outcome": result.outcome.value,
        "findings": findings,
        "images": images,
        "open_items": open_items(result, state),
    }


def _assess(
    env: Configured, case_id: str, path: Path, events: list[dict[str, Any]], state: CaseState
) -> Assessment:
    origin = DataOrigin(events[0]["data"]["data_origin"])
    return assess_case(case_id, path, env.register, state, origin)


def _current(env: Configured, case_id: str, expected_seq: int) -> list[dict[str, Any]]:
    events = env.store.events(case_id)
    if events[-1]["seq"] != expected_seq:
        raise StoreError(409, "state_changed", "Someone changed this document; reload it")
    return events


@router.get("/config")
def config(env: Env) -> dict[str, Any]:
    trial = trial_families(env.register)
    return {
        "assessment_version": ASSESSMENT_VERSION,
        "limits_status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "four_eyes": env.four_eyes,
        "max_mb": env.max_bytes // (1024 * 1024),
        "max_pages": env.max_pages,
        "samples": [
            {"id": k, "file": v.path.name, "group": v.group, **v.choice.as_dict()}
            for k, v in ready_samples(env).items()
        ],
        "genres": sorted(SUPPLIER_GENRES),
        "families": {
            k: {
                "label": f.label,
                "label_zh": f.label_zh,
                "variants": f.variants,
                "trial": k in trial,
            }
            for k, f in load_register(env.register).items()
        },
    }


@router.get("/cases")
def list_cases(env: Env) -> list[dict[str, Any]]:
    out = []
    for case_id in env.store.case_ids():
        try:
            events = env.store.events(case_id)
            out.append(_summary(case_id, events, fold(events)))
        except (StoreError, ReviewError):  # one damaged document must not hide the others
            out.append({"case_id": case_id, "file": case_id, "status": "DAMAGED"})
    return out


async def _body(request: Request, env: Env) -> bytes:
    """Raw body with a hard limit; a browser must preflight this content type."""
    if request.headers.get("content-type") != "application/octet-stream":
        raise ApiError(415, "unsupported_type", "Send the file as application/octet-stream")
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > env.max_bytes:
            raise ApiError(413, "file_too_large", "The file is too large")
    return bytes(content)


@router.post("/cases", status_code=201)
def upload(
    env: Env,
    content: Annotated[bytes, Depends(_body)],
    filename: Annotated[str, Query(min_length=1, max_length=200)],
    actor: Annotated[Name, Query()],
    data_origin: Annotated[DataOrigin, Query()] = DataOrigin.UNVERIFIED,
) -> dict[str, Any]:
    """Keep visitor uploads unverified unless a client supplies a known provenance class."""
    return _guard(
        lambda: _create(env, filename, content, actor, {"data_origin": data_origin.value})
    )


@router.post("/samples/{sample_id}", status_code=201)
def add_sample(env: Env, sample_id: str, actor: Annotated[Name, Query()]) -> dict[str, Any]:
    """Add one of the shipped SYNTHETIC documents, as if the user had uploaded it."""
    sample = ready_samples(env).get(sample_id)
    if sample is None:
        raise ApiError(404, "sample_not_found", "No such sample")
    more = {"data_origin": sample.origin, "sample": sample_id}
    return _guard(
        lambda: _create(env, sample.path.name, sample.path.read_bytes(), actor, more, trusted=True)
    )


def _create(
    env: Configured,
    filename: str,
    content: bytes,
    actor: str,
    more: dict[str, Any],
    *,
    trusted: bool = False,
) -> dict[str, Any]:
    suffix = check_upload(filename, content)
    if env.before_upload is not None:
        env.before_upload(len(content))
    case_id, path = env.store.stage(suffix, content)
    try:
        data = _inspect(env, path, trusted) | {
            "filename": Path(filename.replace("\\", "/")).name,
            "suffix": suffix,
            "sha256": hashlib.sha256(content).hexdigest(),
            **more,
        }
        env.store.create(case_id, actor, data)
    except BaseException:
        env.store.discard(case_id)
        raise
    return _detail(env, case_id, env.store.events(case_id))


def _inspect(env: Configured, path: Path, trusted: bool) -> dict[str, Any]:
    check_archive(path)
    if env.probe is not None and not trusted:
        env.probe(path)
    if path.suffix == ".pdf":
        try:
            with pdfplumber.open(path) as pdf:
                pages = len(pdf.pages)
        except Exception as exc:  # third-party parser on untrusted input
            raise StoreError(422, "unreadable_file", "The PDF cannot be opened") from exc
        if pages > env.max_pages:
            raise StoreError(413, "too_many_pages", f"The PDF has more than {env.max_pages} pages")
    doc = cached_document(path)
    if doc.errors:
        raise StoreError(422, "unreadable_file", "The file cannot be read")
    return {
        "pages": doc.pages,
        "text_layer": doc.text_layer,
        "material_guess": detect_material(doc, load_register(env.register)).as_dict(),
    }


@router.get("/cases/{case_id}")
def get_case(env: Env, case_id: str) -> dict[str, Any]:
    return _guard(lambda: _detail(env, case_id, env.store.events(case_id)))


@router.get("/cases/{case_id}/events")
def get_events(env: Env, case_id: str) -> list[dict[str, Any]]:
    return _guard(lambda: env.store.events(case_id))


@router.post("/cases/{case_id}/material")
def confirm_material(env: Env, case_id: str, body: MaterialIn) -> dict[str, Any]:
    def run() -> dict[str, Any]:
        with env.store.locked(case_id):
            events = _current(env, case_id, body.expected_seq)
            if fold(events).sign_off is not None:
                raise ReviewError("SIGNED_OFF", "the document is signed off")
            choice = Choice(body.family, body.variant, body.genre, body.product, body.lot or None)
            path = env.store.source(case_id, events)
            check_choice(path, env.register, choice, product_missing_ok=body.product_missing_ok)
            data = choice.as_dict()
            if body.family in trial_families(env.register):
                if not body.supplier:
                    raise ReviewError("SUPPLIER_REQUIRED", "say which supplier this is from")
                data["supplier"] = body.supplier
            if env.snapshots is not None:
                data["register"] = env.register.stem
            events = env.store.append(case_id, events, "MATERIAL_CONFIRMED", body.actor, data)
        return _detail(env, case_id, events)

    return _guard(run)


@router.post("/cases/{case_id}/reviews")
def review(env: Env, case_id: str, body: ReviewIn) -> dict[str, Any]:
    return save_review(env, case_id, body)


def save_review(
    base: Configured, case_id: str, body: ReviewIn, origin: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """``origin`` says where the reviewer got the value from, for the history."""

    def run() -> dict[str, Any]:
        with base.store.locked(case_id):
            events = _current(base, case_id, body.expected_seq)
            env = base.pinned(case_id)
            state = fold(events)
            path = env.store.source(case_id, events)
            data = review_data(
                _assess(env, case_id, path, events, state),
                state,
                env.register,
                pages=events[0]["data"]["pages"],
                # Only the acceptance of an AI suggestion can say this, never a request body.
                supplier_spec=(origin or {}).get("basis") == "SUPPLIER_SPEC",
                **body.model_dump(exclude={"actor", "expected_seq"}),
            )
            if origin:
                data["origin"] = dict(origin)
            at = datetime.now(UTC)
            # The new state must be assessable before it becomes part of the history.
            after = _assess(env, case_id, path, events, with_review(state, data, body.actor, at))
            check_judgement(after, data)
            events = env.store.append(case_id, events, "REVIEWED", body.actor, data, at)
        return _detail(env, case_id, events)

    return _guard(run)


@router.post("/cases/{case_id}/sign-off")
def sign_off(base: Env, case_id: str, body: Command) -> dict[str, Any]:
    def run() -> dict[str, Any]:
        with base.store.locked(case_id):
            events = _current(base, case_id, body.expected_seq)
            env = base.pinned(case_id)
            state = fold(events)
            path = env.store.source(case_id, events)
            result = _assess(env, case_id, path, events, state)
            data = sign_off_data(result, state, body.actor, four_eyes=env.four_eyes)
            events = env.store.append(case_id, events, "SIGNED_OFF", body.actor, data)
            if env.signed is not None:
                env.signed(events[0]["data"]["sha256"], state, result)
        return _detail(env, case_id, events)

    return _guard(run)


_RENDER = Lock()  # PDFium must not be used by two threads at once


@router.get("/cases/{case_id}/pages/{number}.png")
def page_image(env: Env, case_id: str, number: int) -> FileResponse:
    def run() -> Path:
        events = env.store.events(case_id)
        if events[0]["data"]["suffix"] != ".pdf" or not 1 <= number <= events[0]["data"]["pages"]:
            raise StoreError(404, "page_not_found", "No such page image")
        out = env.store.page_image(case_id, number)
        if not out.is_file():
            part = out.with_suffix(f".{os.getpid()}-{id(events)}.part")
            try:
                with _RENDER:
                    save_page_image(env.store.source(case_id, events), number, part)
                part.replace(out)
            except FileNotFoundError as error:  # the documents were deleted meanwhile
                raise StoreError(404, "page_not_found", "No such page image") from error
        return out

    return FileResponse(_guard(run), media_type="image/png")
