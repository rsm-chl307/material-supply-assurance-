"""Set up a new material in four steps, and learn names from reviews (ADR-046, stage M2).

A draft lives in files next to the settings, not in the database: the uploaded documents have no
verified origin, and ``msa_dev`` accepts SYNTHETIC records only. The database gets the finished
settings alone. Uploaded files are deleted with the draft or when the trial starts.

The AI proposes items, units and names. A limit comes from the company's own document or from
the person, and every limit and name needs a person's answer before the trial can start.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from itertools import zip_longest
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from spec_compliance.assessment.review import CaseState, Choice, assess_case, cached_document
from spec_compliance.assessment.view import finding_views
from spec_compliance.llm_fallback import ModelConfig
from spec_compliance.material_setup import (
    COMPANY,
    READABLE_UNITS,
    SetupFile,
    SetupRefused,
    propose,
)
from spec_compliance.v3.register import skeleton

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.routers.spec_cases import Env, Name, _body, _guard, _inspect, access
from msa_backend.spec_admin import (
    KEYS,
    AdminService,
    ItemEdit,
    Known,
    Reason,
    SettingError,
    Unlocked,
    _visitor,
    checked_limits,
    plausible,
)
from msa_backend.spec_ai import AiService, _failure
from msa_backend.spec_cases import check_upload
from msa_backend.spec_store import compact, replace_file

VARIANT = "STANDARD"
KINDS = (COMPANY, "SUPPLIER_DATASHEET", "COA_OR_CERT")
MAX_FILES = 5
MAX_DRAFTS = 20
SHOWN = 5  # sample readings a person is asked to check
_ID = re.compile(r"[0-9a-f]{32}")
_CJK = re.compile(r"[\u3400-\u9fff]")


class NameDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=80)
    source: dict[str, Any] | None = None  # file, page or cell, quote
    typed: bool = False  # by a person, not proposed
    answer: Literal["YES", "NO", "LATER"] | None = None


class ItemDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_en: str = Field(default="", max_length=80)
    name_zh: str = Field(default="", max_length=80)
    shape: Literal["MIN", "MAX", "RANGE", "NOMINAL_TOL", "CATEGORICAL", "ATTESTATION"]
    unit: str = Field(default="1", max_length=20)
    other_unit: str = Field(default="", max_length=30)
    critical: bool = False
    names: list[NameDraft] = Field(default_factory=list, max_length=40)
    limits: dict[str, Any] | None = None
    limit_source: dict[str, Any] | None = None
    limit_confirmed: bool = False  # typed, or read in the company's document and confirmed
    unusual_ok: bool = False


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_en: str = Field(default="", max_length=80)
    name_zh: str = Field(default="", max_length=80)
    items: list[ItemDraft] = Field(max_length=30)


def _label(i: ItemDraft) -> str:
    return i.name_zh.strip() or i.name_en.strip() or "?"


def _slug(text: str, size: int) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")[:size].strip("_")


def material_code(name_en: str) -> str:
    code = _slug(name_en, 30)
    if not re.fullmatch(r"[A-Z][A-Z0-9_]+", code):
        raise SettingError("setup_name_en", "an English name is needed")
    return code


def draft_payload(draft: Mapping[str, Any], prefixes: set[str]) -> tuple[str, dict[str, Any]]:
    """(material code, settings) of a complete draft, or the first thing that is missing."""
    code = material_code(draft["name_en"])
    label_zh = draft["name_zh"].strip() or draft["name_en"].strip()
    letters = re.sub(r"[^A-Z]", "", code)
    prefix = next(p for n in range(100) if (p := f"{letters[:2]}{n or ''}") not in prefixes)
    items = [ItemDraft.model_validate(i) for i in draft["items"]]
    if not items:
        raise SettingError("setup_no_items", "keep at least one item")
    ctqs: list[dict[str, Any]] = []
    taken: dict[str, str] = {}
    for n, i in enumerate(items, 1):
        label = _label(i)
        number = i.shape not in ("CATEGORICAL", "ATTESTATION")
        if label == "?":
            raise SettingError("setup_item_name", "an item has no name")
        if number and i.unit not in READABLE_UNITS:
            raise SettingError("setup_unit", "this unit cannot be read yet", label)
        if i.limits is None or not i.limit_confirmed:
            raise SettingError("setup_limit_open", "fill in the requirement", label)
        if any(x.answer is None for x in i.names):
            raise SettingError("setup_names_open", "answer every question about names", label)
        ctq: dict[str, Any] = {
            "ctq_id": f"{prefix}.{_slug(i.name_en, 20) or f'ITEM_{n}'}",
            "name": i.name_en.strip() or label,
            "aliases": {"en": [], "zh": []},
            "criticality": "CRITICAL" if i.critical else "MAJOR",
            "kind": "NUMERIC" if number else i.shape,
            "comparator": i.shape,
            "unit": i.unit if number else "1",
            "requirement": {},
            "basis": "ADMINISTRATOR",
        }
        if any(c["ctq_id"] == ctq["ctq_id"] for c in ctqs):
            ctq["ctq_id"] = f"{ctq['ctq_id'][:20]}_{n}"
        try:
            ctq["requirement"] = checked_limits(ctq, i.limits, unusual_ok=i.unusual_ok)
        except SettingError as exc:
            raise SettingError(exc.code, exc.message, label) from None
        if number:
            ctq["plausible"] = plausible(ctq, [VARIANT])
        for text in (i.name_en, i.name_zh, *(x.text for x in i.names if x.answer == "YES")):
            text = " ".join(text.split())
            key = skeleton(text)
            if not key:
                continue
            if taken.setdefault(key, label) != label:
                raise SettingError("setup_name_twice", f"“{text}” also names {taken[key]}", label)
            names = ctq["aliases"]["zh" if _CJK.search(text) else "en"]
            if text not in names:
                names.append(text)
        ctqs.append(ctq)
    return code, {
        "prefix": prefix,
        "label": draft["name_en"].strip(),
        "label_zh": label_zh,
        "variants": {VARIANT: draft["name_en"].strip()},
        "trial": True,
        "ctqs": ctqs,
    }


class SetupService:
    def __init__(
        self,
        admin: AdminService,
        ai: AiService | None,
        drafts: Path | None = None,
        *,
        quotes: bool = True,  # False: keep no text of a document in the questions
    ) -> None:
        self.admin, self.ai = admin, ai
        self.root = drafts or admin.folder / "setups"
        self.quotes = quotes
        self._lock = threading.RLock()
        self._calling = threading.BoundedSemaphore(1)

    # ------------------------------------------------------------------ files
    def _dir(self, setup_id: str) -> Path:
        path = self.root / setup_id
        if not _ID.fullmatch(setup_id) or not (path / "setup.json").is_file():
            raise ApiError(404, "setup_not_found", "This setup no longer exists")
        return path

    def get(self, setup_id: str) -> dict[str, Any]:
        out: dict[str, Any] = json.loads((self._dir(setup_id) / "setup.json").read_text("utf-8"))
        return out

    def _save(self, draft: dict[str, Any]) -> dict[str, Any]:
        replace_file(self.root / draft["id"] / "setup.json", compact(draft))
        return draft

    def drafts(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        found = [p.parent.name for p in self.root.glob("*/setup.json")]
        all_ = [self.get(i) for i in found if _ID.fullmatch(i)]
        keys = ("id", "name", "name_zh", "created_at")
        return [{k: d[k] for k in keys} for d in sorted(all_, key=lambda d: str(d["created_at"]))]

    def begin(self, name: str) -> dict[str, Any]:
        with self._lock:
            if len(self.drafts()) >= MAX_DRAFTS:
                raise ApiError(409, "setup_too_many", "Remove a draft before adding another")
            zh = bool(_CJK.search(name))
            return self._save(
                {
                    "id": uuid.uuid4().hex,
                    "name": name,
                    "name_en": "" if zh else name,
                    "name_zh": name if zh else "",
                    "created_at": datetime.now(UTC).isoformat(),
                    "files": [],
                    "items": [],
                    "dropped": [],
                    "ai": None,
                }
            )

    def discard(self, setup_id: str) -> None:
        with self._lock:
            shutil.rmtree(self._dir(setup_id))

    def add_file(self, env: Any, setup_id: str, name: str, kind: str, content: bytes) -> Any:
        with self._lock:
            draft = self.get(setup_id)
            if len(draft["files"]) >= MAX_FILES:
                raise ApiError(409, "setup_too_many_files", "At most five files")
            suffix = check_upload(name, content)
            if env.room is not None:
                env.room(len(content))
            stored = f"{uuid.uuid4().hex}{suffix}"
            path = self._dir(setup_id) / stored
            path.write_bytes(content)
            path.chmod(0o600)
            try:
                info = _inspect(env, path, trusted=False)
            except BaseException:
                path.unlink()
                raise
            shown = Path(name.replace("\\", "/")).name
            draft["files"].append(
                {"name": shown, "kind": kind, "stored": stored, "readable": info["text_layer"]}
            )
            return self._save(draft)

    def remove_file(self, setup_id: str, stored: str) -> dict[str, Any]:
        with self._lock:
            draft = self.get(setup_id)
            if stored in {f["stored"] for f in draft["files"]}:
                (self._dir(setup_id) / stored).unlink(missing_ok=True)
                draft["files"] = [f for f in draft["files"] if f["stored"] != stored]
            return self._save(draft)

    def _files(self, draft: Mapping[str, Any]) -> list[tuple[SetupFile, Path]]:
        folder = self._dir(draft["id"])
        out = []
        for f in draft["files"]:
            path = folder / f["stored"]
            out.append((SetupFile(f["name"], f["kind"], cached_document(path)), path))
        return out

    # ------------------------------------------------------------------ step 1 and 2
    def ask_ai(self, setup_id: str, visitor: str, consent: bool) -> dict[str, Any]:
        draft = self.get(setup_id)
        ai = self.ai
        if ai is None or ai.gateway is None or not ai.live or ai.gateway.kill_switch_active():
            raise ApiError(503, "ai_not_available", "The AI is switched off")
        if draft["files"] and not consent:
            raise ApiError(403, "ai_consent_required", "Agree first that the text goes to the AI")
        if not self._calling.acquire(blocking=False):
            raise ApiError(503, "busy", "Another proposal is being made")
        try:
            files = [f for f, _ in self._files(draft)]
            config = ModelConfig(
                ai.settings.model, user_id=f"admin-{visitor[:16]}", agent="spec_setup"
            )
            try:
                done = propose(
                    ai.gateway, draft["name"], files, config, self._dir(setup_id) / "replies"
                )
            except SetupRefused as exc:
                raise ApiError(
                    422, f"setup_{str(exc).lower()}", "These files cannot be sent"
                ) from exc
        finally:
            self._calling.release()
        if done.proposal is None:
            raise ApiError(*_failure(done.problem))
        with self._lock:
            draft = self.get(setup_id)
            spent = (draft["ai"] or {}).get("usd", 0)
            p = done.proposal
            draft["name_en"] = draft["name_en"] or p["name_en"]
            draft["name_zh"] = draft["name_zh"] or p["name_zh"]
            draft["items"] = [ItemDraft.model_validate(i).model_dump() for i in p["items"]]
            draft["dropped"] = p["dropped"]
            draft["ai"] = {
                "model": ai.settings.model,
                "usd": round(spent + done.micro_usd / 1e6, 6),
                "documents": len(files),
            }
            return self._save(draft)

    def update(self, setup_id: str, new: DraftIn) -> dict[str, Any]:
        with self._lock:
            draft = self.get(setup_id)
            return self._save(draft | new.model_dump())

    # ------------------------------------------------------------------ step 4
    def _settings(self, draft: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
        with self.admin._lock:
            prefixes = {h[-1].payload["prefix"] for h in self.admin.history.values()}
        code, payload = draft_payload(draft, prefixes)
        if code in self.admin.history:
            raise ApiError(409, "setup_exists", "This material already exists")
        return code, payload

    def check(self, setup_id: str, products: Mapping[str, str]) -> dict[str, Any]:
        """Is the draft complete, does it disturb other materials, and what would be read."""
        draft = self.get(setup_id)
        code, payload = self._settings(draft)
        tried = self.admin._try(code, payload, [c["ctq_id"] for c in payload["ctqs"]])
        with self.admin._lock:
            families = {k: h[-1].payload for k, h in self.admin.history.items()}
        register = self.admin._write({**families, code: payload})
        documents: list[dict[str, Any]] = []
        for (file, path), stored in zip(self._files(draft), draft["files"], strict=True):
            product = products.get(stored["stored"], "").strip()
            if file.kind == COMPANY or not product:
                continue
            choice = Choice(code, VARIANT, file.kind, product)
            state = CaseState(choice=choice, confirmed_at=datetime(2026, 1, 1, tzinfo=UTC))
            done = assess_case("SETUP", path, register, state, DataOrigin.UNVERIFIED)
            readings: list[dict[str, Any]] = []
            unclear: list[dict[str, Any]] = []
            missing: list[dict[str, Any]] = []
            for v in finding_views(done, register, VARIANT):
                got = v["extraction"] or {}
                if v["kind"] != "ATTESTATION" and got.get("status") != "STATED":
                    seen = got.get("status") == "NEEDS_REVIEW"
                    names = {k: v[k] for k in ("ctq_id", "name", "name_zh")}
                    (unclear if seen else missing).append(names)
                if got.get("status") == "STATED" and got.get("citation"):
                    cit = got["citation"]
                    readings.append(
                        {
                            "file": file.name,
                            "ctq_id": v["ctq_id"],
                            "name": v["name"],
                            "name_zh": v["name_zh"],
                            "unit": v["unit"],
                            "value": got["value"],
                            "page": next(iter(cit.get("pages") or []), None),
                            "quote": cit["quote"][:300],
                        }
                    )
            documents.append(
                {
                    "file": file.name,
                    "readings": readings,
                    "unclear": unclear,
                    "missing": missing,
                }
            )
        # A few of every document, not only of the first one.
        turns = zip_longest(*(d["readings"] for d in documents))
        shown = [r for turn in turns for r in turn if r is not None]
        return {
            "code": code,
            "items": len(payload["ctqs"]),
            "blocked": tried["blocked"],
            "readings": shown[:SHOWN],
            "read": len(shown),
            "documents": [
                {k: v for k, v in d.items() if k != "readings"} | {"read": len(d["readings"])}
                for d in documents
            ],
        }

    def start(self, setup_id: str, why: str, who: str) -> dict[str, Any]:
        with self._lock:
            draft = self.get(setup_id)
            code, payload = self._settings(draft)
            view = self.admin.create(code, payload, why, who)
            later = [
                (c["ctq_id"], n)
                for c, i in zip(payload["ctqs"], draft["items"], strict=True)
                for n in i["names"]
                if n["answer"] == "LATER"
            ]
            for ctq_id, n in later:
                source = n["source"] or {}
                self.learn(code, ctq_id, n["text"], source.get("file", ""), source.get("quote", ""))
            self.discard(setup_id)
            return view

    # ------------------------------------------------------------------ inbox
    def questions(self) -> list[dict[str, Any]]:
        return self.admin.notes.read("questions")

    def learn(self, material: str, ctq_id: str, name: str, file: str, quote: str) -> None:
        """Ask once whether ``name`` is another name of the item. Never adds it."""
        with self._lock:
            if material not in self.admin.history:
                return
            ctqs = self.admin.current(material).payload["ctqs"]
            item = next((c for c in ctqs if c["ctq_id"] == ctq_id), None)
            key = skeleton(name)
            rows = self.questions()
            asked = {(q["material"], q["ctq_id"], skeleton(q["name"])) for q in rows}
            if item is None or not key or (material, ctq_id, key) in asked:
                return
            aliases = (item["name"], *item["aliases"]["en"], *item["aliases"]["zh"])
            if key in {skeleton(a) for a in aliases}:
                return
            rows.append(
                {
                    "id": uuid.uuid4().hex,
                    "material": material,
                    "ctq_id": ctq_id,
                    "name": name,
                    "file": file if self.quotes else "",
                    "quote": quote[:300] if self.quotes else "",
                    "asked_at": datetime.now(UTC).isoformat(),
                    "answer": None,
                    "answered_by": None,
                }
            )
            self.admin.notes.write("questions", rows)

    def inbox(self) -> list[dict[str, Any]]:
        """Open questions with the names a person knows."""
        out = []
        for q in self.questions():
            if q["answer"] is not None:
                continue
            p = self.admin.current(q["material"]).payload
            item = next((c for c in p["ctqs"] if c["ctq_id"] == q["ctq_id"]), None)
            if item is not None:
                out.append(
                    {
                        **q,
                        "label": p["label"],
                        "label_zh": p["label_zh"],
                        "item": item["name"],
                        "item_zh": (item["aliases"]["zh"] or [""])[0],
                    }
                )
        return out

    def answer(self, question_id: str, yes: bool, who: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.questions()
            q = next((x for x in rows if x["id"] == question_id and x["answer"] is None), None)
            if q is None:
                raise ApiError(404, "question_not_found", "This question was already answered")
            if yes:
                now = self.admin.current(q["material"])
                old = next(c for c in now.payload["ctqs"] if c["ctq_id"] == q["ctq_id"])["aliases"]
                lang = "zh" if _CJK.search(q["name"]) else "en"
                names = {f"names_{lang}": [*old[lang], q["name"]]}
                edit = ItemEdit.model_validate({"ctq_id": q["ctq_id"], **names})
                why = f"Name confirmed from a review: {q['name']}"
                self.admin.save(q["material"], now.version, [edit], why, who)
            q["answer"], q["answered_by"] = ("YES" if yes else "NO"), who
            self.admin.notes.write("questions", rows)
            return self.inbox()


# --------------------------------------------------------------------------------- routes


def _setup(env: Env, _: Unlocked) -> SetupService:
    service: SetupService = env.setup
    return service


Setup = Annotated[SetupService, Depends(_setup)]
Visitor = Annotated[str, Depends(_visitor)]
setup_router = APIRouter(prefix="/spec/admin", tags=["spec-setup"], dependencies=[Depends(access)])
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


class BeginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Label


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool = False


class ProductsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products: dict[str, Annotated[str, Field(max_length=80)]] = Field(
        default_factory=dict, max_length=MAX_FILES
    )


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: Name
    reason: Reason


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    yes: bool
    actor: Name


@setup_router.get("/setup-options")
def options(env: Env, _: Known) -> dict[str, Any]:
    ai: AiService | None = env.setup.ai
    gateway = ai.gateway if ai is not None and ai.live else None
    return {
        "units": list(READABLE_UNITS),
        "kinds": list(KINDS),
        "fields": KEYS,
        "ai": env.may_ask_ai and gateway is not None and not gateway.kill_switch_active(),
        "ai_after_sign_in": not env.may_ask_ai,
    }


@setup_router.get("/setups")
def drafts(setup: Setup) -> list[dict[str, Any]]:
    return setup.drafts()


@setup_router.post("/setups", status_code=201)
def begin(setup: Setup, body: BeginIn) -> dict[str, Any]:
    return setup.begin(body.name)


@setup_router.get("/setups/{setup_id}")
def draft(setup: Setup, setup_id: str) -> dict[str, Any]:
    return setup.get(setup_id)


@setup_router.delete("/setups/{setup_id}")
def discard(setup: Setup, setup_id: str) -> dict[str, bool]:
    setup.discard(setup_id)
    return {"deleted": True}


@setup_router.post("/setups/{setup_id}/files", status_code=201)
def add_file(
    request: Request,
    setup: Setup,
    setup_id: str,
    content: Annotated[bytes, Depends(_body)],
    filename: Annotated[str, Query(min_length=1, max_length=200)],
    kind: Annotated[Literal["COMPANY_SPEC", "SUPPLIER_DATASHEET", "COA_OR_CERT"], Query()],
) -> dict[str, Any]:
    env = request.app.state.spec_access(request, None)
    out: dict[str, Any] = _guard(lambda: setup.add_file(env, setup_id, filename, kind, content))
    return out


@setup_router.delete("/setups/{setup_id}/files/{stored}")
def remove_file(setup: Setup, setup_id: str, stored: str) -> dict[str, Any]:
    return setup.remove_file(setup_id, stored)


@setup_router.post("/setups/{setup_id}/propose")
def ask_ai(env: Env, setup: Setup, visitor: Visitor, setup_id: str, body: AskIn) -> dict[str, Any]:
    if not env.may_ask_ai:
        raise ApiError(403, "sign_in_required", "Sign in before the AI can be asked")
    return setup.ask_ai(setup_id, visitor, body.consent)


@setup_router.put("/setups/{setup_id}")
def update(setup: Setup, setup_id: str, body: DraftIn) -> dict[str, Any]:
    return setup.update(setup_id, body)


@setup_router.post("/setups/{setup_id}/check")
def check(setup: Setup, setup_id: str, body: ProductsIn) -> dict[str, Any]:
    return setup.check(setup_id, body.products)


@setup_router.post("/setups/{setup_id}/start")
def start(setup: Setup, setup_id: str, body: StartIn) -> dict[str, Any]:
    return setup.start(setup_id, body.reason, body.actor)


@setup_router.get("/questions")
def questions(setup: Setup) -> list[dict[str, Any]]:
    return setup.inbox()


@setup_router.post("/questions/{question_id}")
def answer(setup: Setup, question_id: str, body: AnswerIn) -> list[dict[str, Any]]:
    return setup.answer(question_id, body.yes, body.actor)
