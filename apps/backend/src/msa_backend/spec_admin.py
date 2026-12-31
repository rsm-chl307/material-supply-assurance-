"""Material settings an administrator can change without an engineer (ADR-046, stage M1).

A setting is what the reviewer needs to know about one material: the items, the names suppliers
use for them, the buyer's limits and which items are critical. Every change is a new version in
PostgreSQL; nothing is overwritten. The settings in use are also written to a file named by its
SHA-256, because the review reads a register file; a review keeps the file it was confirmed with.

Before a change is saved it is tried on the shipped sample documents. If an item that was not
edited gets another result there, the change is refused.
"""

from __future__ import annotations

import copy
import json
import threading
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends
from psycopg.types.json import Json, Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from spec_compliance.assessment.bridge import Assessment
from spec_compliance.assessment.plausibility import load_category_forms, load_ranges
from spec_compliance.assessment.review import CaseState, actor_key, assess_case, cached_document
from spec_compliance.v3.material import detect_material
from spec_compliance.v3.register import load_register, skeleton

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.routers.spec_cases import Env, Name, Sample, access
from msa_backend.spec_password import PasswordGate
from msa_backend.spec_store import (
    Conflict,
    FolderNotes,
    Notes,
    Store,
    Version,
    Versions,
    compact,
    digest,
    replace_file,
)

IMPORT_REASON = "Imported from the shipped register"
# What a trial needs before it can be ended by a person.
TRIAL = {"documents": 10, "suppliers": 3, "readings": 50, "critical": 5}
KEYS = {
    "MIN": ("lower",),
    "MAX": ("upper",),
    "RANGE": ("lower", "upper"),
    "NOMINAL_TOL": ("nominal", "tol"),
    "CATEGORICAL": ("allowed",),
    "ATTESTATION": ("text",),
}
TWO_SIDED = ("nominal", "tol_plus", "tol_minus")  # NOMINAL_TOL with a different tolerance each way


# ------------------------------------------------------------------------------- versions


class PostgresVersions:
    """``core.material_setting_version`` with one ``audit.event`` per version."""

    def __init__(self, url: str) -> None:
        self._url = url

    def all(self) -> list[Version]:
        with psycopg.connect(self._url, connect_timeout=5) as conn:
            rows = conn.execute(
                """SELECT material_code,version,payload,payload_sha256,reason,changed_by,
                          changed_at,restored_from
                   FROM core.material_setting_version ORDER BY material_code,version"""
            ).fetchall()
        for r in rows:
            if digest(r[2]) != r[3]:
                raise ValueError(f"{r[0]} version {r[1]} does not match its hash")
        return [Version(r[0], r[1], r[2], *r[4:]) for r in rows]

    def add(self, new: Version) -> None:
        sha = digest(new.payload)
        try:
            with psycopg.connect(self._url, connect_timeout=5) as conn:
                conn.execute(
                    """INSERT INTO core.material_setting_version
                       (material_code,version,payload,payload_sha256,restored_from,reason,
                        changed_by,changed_at,data_origin)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'SYNTHETIC')""",
                    (
                        new.material,
                        new.version,
                        Json(new.payload, dumps=compact),
                        sha,
                        new.restored_from,
                        new.reason,
                        new.changed_by,
                        new.changed_at,
                    ),
                )
                conn.execute(
                    """INSERT INTO audit.event
                       (occurred_at,actor_kind,actor_id,action,entity_type,entity_id,after,
                        reason,annotations,data_origin)
                       VALUES (%s,%s,%s,'CREATE','material_setting',%s,%s,%s,%s,'SYNTHETIC')""",
                    (
                        new.changed_at,
                        "SYSTEM" if new.reason == IMPORT_REASON else "HUMAN",
                        new.changed_by,
                        new.material,
                        Jsonb({"version": new.version, "sha256": sha}),
                        new.reason,
                        Jsonb({"identity": "SELF_DECLARED", "restored_from": new.restored_from}),
                    ),
                )
        except psycopg.errors.UniqueViolation as exc:
            raise Conflict from exc


# --------------------------------------------------------------------------- editing rules


class SettingError(ApiError):
    def __init__(self, code: str, message: str, item: str | None = None) -> None:
        super().__init__(422, code, f"{item}: {message}" if item else message)
        self.details = [{"item": item}] if item else None  # so the page can name it


def limits(ctq: Mapping[str, Any], variant: str) -> dict[str, Any] | None:
    """What the buyer requires of this variant; None if the item does not apply to it."""
    overrides = ctq.get("variant_requirements", {})
    if variant in overrides and overrides[variant] is None:
        return None
    return {**ctq["requirement"], **overrides.get(variant, {})}


def shape_of(ctq: Mapping[str, Any]) -> str:
    return str(ctq["comparator"] if ctq["kind"] == "NUMERIC" else ctq["kind"])


def _number(value: Any, item: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        number = Decimal("NaN")
    if not number.is_finite():
        raise SettingError("setting_number", "this is not a number", item)
    return number


def checked_limits(
    ctq: Mapping[str, Any], given: Mapping[str, Any], *, unusual_ok: bool
) -> dict[str, Any]:
    """The limits as stored, or an error the page can show next to the field."""
    item, shape = ctq["ctq_id"], shape_of(ctq)
    keys = KEYS[shape]
    if shape == "NOMINAL_TOL" and "tol_plus" in given:
        keys = TWO_SIDED
    if set(given) != set(keys):
        raise SettingError("setting_incomplete", "fill in every field", item)
    if shape == "ATTESTATION":
        text = str(given["text"]).strip()
        if not text or len(text) > 300:
            raise SettingError("setting_incomplete", "describe what is required", item)
        return {"text": text}
    if shape == "CATEGORICAL":
        if not isinstance(given["allowed"], list):
            raise SettingError("setting_incomplete", "give the accepted values", item)
        allowed = list(dict.fromkeys(str(a).strip() for a in given["allowed"] if str(a).strip()))
        if not allowed:
            raise SettingError("setting_incomplete", "give at least one accepted value", item)
        form = load_category_forms().get(item)
        if form and any(not form.fullmatch(a) for a in allowed):
            raise SettingError("setting_category", "this value cannot be recognised", item)
        return {"allowed": allowed}
    n = {k: _number(given[k], item) for k in keys}
    if shape == "RANGE" and n["lower"] >= n["upper"]:
        raise SettingError("setting_order", "the lower limit must be below the upper limit", item)
    ends = list(n.values())
    if shape == "NOMINAL_TOL":
        plus, minus = _tolerances(n)
        if plus < 0 or minus < 0 or plus + minus == 0:
            raise SettingError("setting_tolerance", "the tolerance must be above zero", item)
        ends = [n["nominal"] - minus, n["nominal"] + plus]
    if ctq["unit"] not in ("degC", "%/degC", "1") and not unusual_ok and min(ends) < 0:
        raise SettingError("setting_unusual", "a negative value is unusual for this unit", item)
    rng = load_ranges().get(item)
    if rng and not unusual_ok and not all(rng.lower <= e <= rng.upper for e in ends):
        raise SettingError(
            "setting_unusual", f"unusual; expected {rng.lower} to {rng.upper} {rng.unit}", item
        )
    return {k: str(given[k]).strip() for k in keys}


def _tolerances(n: Mapping[str, Any]) -> tuple[Any, Any]:
    """(plus, minus); "tol" stands for both."""
    return (n["tol_plus"], n["tol_minus"]) if "tol_plus" in n else (n["tol"], n["tol"])


def _two_sided(value: Mapping[str, Any]) -> dict[str, Any]:
    plus, minus = _tolerances(value)
    return {"nominal": value["nominal"], "tol_plus": plus, "tol_minus": minus}


def _store_limits(ctq: dict[str, Any], new: Mapping[str, dict[str, Any]]) -> None:
    """Change the shared requirement if every variant that uses it agrees, else the variant's."""
    overrides = dict(ctq.get("variant_requirements", {}))
    # A variant's limits are laid over the shared ones, so all of them need the same fields.
    if any("tol_plus" in x for x in (*new.values(), ctq["requirement"], *overrides.values()) if x):
        new = {v: _two_sided(x) for v, x in new.items()}
        for v, x in overrides.items():
            overrides[v] = x and _two_sided({**ctq["requirement"], **x})
        ctq["requirement"] = _two_sided(ctq["requirement"])
    shared = [v for v in new if v not in overrides]
    if shared and all(new[v] == new[shared[0]] for v in shared):
        ctq["requirement"] = dict(new[shared[0]])
    for v, value in new.items():
        if value != {**ctq["requirement"], **(overrides.get(v) or {})}:
            overrides[v] = dict(value)
    if overrides:
        ctq["variant_requirements"] = overrides


def plausible(ctq: Mapping[str, Any], variants: Iterable[str]) -> dict[str, str]:
    """A very wide range around the limits. A reading outside goes to a person, never to FAIL."""
    given = [x for v in variants if (x := limits(ctq, v)) is not None]
    ends = []
    for g in given:
        n = {k: Decimal(str(x)) for k, x in g.items()}
        if "nominal" in n:
            plus, minus = _tolerances(n)
            ends += [n["nominal"] - minus, n["nominal"] + plus]
        else:
            ends += list(n.values())
    wide = Decimal(1000 if ctq["unit"] == "ohm*cm" else 10)
    low, high = min(ends), max(ends)
    lower = low / wide if low > 0 else low * wide
    upper = high * wide if high > 0 else high / wide
    if ctq["comparator"] == "MAX":
        lower = min(lower, -upper if ctq["unit"] in ("degC", "%/degC", "1") else Decimal(0))
    if lower >= upper:
        upper = lower + 1
    return {"lower": str(lower), "upper": str(upper)}


def checked_names(ctq: Mapping[str, Any], en: list[str], zh: list[str]) -> dict[str, list[str]]:
    out = {}
    for lang, given in (("en", en), ("zh", zh)):
        names = list(dict.fromkeys(" ".join(n.split()) for n in given if n.strip()))
        if any(len(n) < 2 or len(n) > 80 or not skeleton(n) for n in names):
            raise SettingError("setting_name", "a name has 2 to 80 characters", ctq["ctq_id"])
        out[lang] = names
    if not out["en"] and not out["zh"]:
        raise SettingError("setting_no_name", "keep at least one name", ctq["ctq_id"])
    return out


def _names(ctq: Mapping[str, Any]) -> set[str]:
    return {skeleton(n) for n in (ctq["name"], *ctq["aliases"]["en"], *ctq["aliases"]["zh"])}


class ItemEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ctq_id: str = Field(max_length=64)
    critical: bool | None = None
    names_en: list[Annotated[str, Field(max_length=200)]] | None = Field(None, max_length=40)
    names_zh: list[Annotated[str, Field(max_length=200)]] | None = Field(None, max_length=40)
    limits: dict[str, dict[str, Any]] | None = None  # variant -> limits
    unusual_ok: bool = False


def edited(payload: Mapping[str, Any], edits: list[ItemEdit]) -> tuple[dict[str, Any], list[str]]:
    """A changed copy and the items that really changed."""
    new = copy.deepcopy(dict(payload))
    by_id = {c["ctq_id"]: c for c in new["ctqs"]}
    changed = []
    for e in edits:
        c = by_id.get(e.ctq_id)
        if c is None:
            raise SettingError("setting_unknown", "no such item", e.ctq_id)
        before = copy.deepcopy(c)
        if e.critical is not None and e.critical != (c["criticality"] == "CRITICAL"):
            c["criticality"] = "CRITICAL" if e.critical else "MAJOR"
        if e.names_en is not None or e.names_zh is not None:
            old = c["aliases"]
            c["aliases"] = checked_names(
                c,
                old["en"] if e.names_en is None else e.names_en,
                old["zh"] if e.names_zh is None else e.names_zh,
            )
            for other in new["ctqs"]:
                both = (_names(c) - _names(before)) & _names(other)
                if other is not c and both:
                    raise SettingError(
                        "setting_name_taken", f"also a name of {other['name']}", e.ctq_id
                    )
        if e.limits is not None:
            wanted = {}
            for variant, given in e.limits.items():
                current = limits(c, variant) if variant in new["variants"] else None
                if current is None:
                    raise SettingError("setting_unknown", "does not apply here", e.ctq_id)
                if given != current:
                    wanted[variant] = checked_limits(c, given, unusual_ok=e.unusual_ok)
            if wanted:
                rest = {
                    v: cur
                    for v in new["variants"]
                    if v not in wanted and (cur := limits(c, v)) is not None
                }
                _store_limits(c, {**rest, **wanted})
                if "plausible" in c:
                    c["plausible"] = plausible(c, new["variants"])
        if c != before:
            changed.append(e.ctq_id)
    return new, changed


# -------------------------------------------------------------------------------- service


class AdminService:
    def __init__(
        self,
        versions: Versions,
        shipped: Path,
        folder: Path,
        password: PasswordGate | None,  # None: the settings belong to whoever asks (accounts)
        samples: Mapping[str, Sample],
        *,
        notes: Notes | None = None,
        blank: bool = False,  # start without materials; they can be added as examples
    ) -> None:
        self.versions, self.folder, self.password = versions, folder, password
        self.samples = samples
        self.notes: Notes = notes or FolderNotes(folder)
        self.blank = blank
        self._shipped: dict[str, Any] = json.loads(shipped.read_text("utf-8"))
        self._lock = threading.RLock()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if blank:
            self.reload()
        else:
            self.add_examples()

    def add_examples(self) -> None:
        """The materials that ship with the service, except those already there."""
        with self._lock:
            known = {v.material for v in self.versions.all()}
            for code, payload in self._shipped["families"].items():
                if code not in known:
                    first = Version(code, 1, payload, IMPORT_REASON, "SpecGuard", datetime.now(UTC))
                    try:
                        self.versions.add(first)
                    except Conflict:  # another instance was faster
                        continue
            self.reload()

    def clear(self) -> None:
        """Delete everything, on request of the person it belongs to."""
        with self._lock:
            if not self.blank:
                raise ApiError(409, "settings_shared", "These settings are shared")
            store: Store = self.versions  # type: ignore[assignment]
            store.clear()
            self.reload()

    def export(self) -> dict[str, Any]:
        with self._lock:
            return {
                "materials": [
                    {"code": k, **v.summary(), "settings": v.payload}
                    for k, h in self.history.items()
                    for v in h
                ],
                "trials": {k: self.notes.read(f"trial-{k}") for k in self.history},
                "questions": self.notes.read("questions"),
            }

    def reload(self) -> None:
        with self._lock:
            history: dict[str, list[Version]] = {}
            for v in self.versions.all():
                history.setdefault(v.material, []).append(v)
            self.history = history
            self.register = self._write({k: h[-1].payload for k, h in history.items()})

    def _write(self, families: Mapping[str, Any]) -> Path:
        shipped = self._shipped["families"]
        order = [*(k for k in shipped if k in families), *(k for k in families if k not in shipped)]
        data = {**self._shipped, "families": {k: families[k] for k in order}}
        if data["families"] != shipped:
            # Requirement ids carry the version, so another content needs another version.
            data["register_version"] = f"{data['register_version']}.{digest(data['families'])[:8]}"
        path = self.folder / f"{digest(data)}.json"
        if not path.is_file():
            replace_file(path, compact(data))
        return path

    # ------------------------------------------------------------------ reading
    def current(self, code: str) -> Version:
        with self._lock:
            if code not in self.history:
                raise ApiError(404, "setting_unknown", "No such material")
            return self.history[code][-1]

    def overview(self) -> list[dict[str, Any]]:
        with self._lock:
            order = json.loads(self.register.read_text("utf-8"))["families"]
            return [
                {
                    "code": k,
                    "label": self.history[k][-1].payload["label"],
                    "label_zh": self.history[k][-1].payload["label_zh"],
                    "items": len(self.history[k][-1].payload["ctqs"]),
                    **self.history[k][-1].summary(),
                }
                for k in order
            ]

    def view(self, code: str) -> dict[str, Any]:
        now = self.current(code)
        p = now.payload
        items = [
            {
                "ctq_id": c["ctq_id"],
                "name": c["name"],
                "name_zh": (c["aliases"]["zh"] or [""])[0],
                "critical": c["criticality"] == "CRITICAL",
                "shape": shape_of(c),
                "unit": "" if c["unit"] == "1" else c["unit"],
                "names_en": c["aliases"]["en"],
                "names_zh": c["aliases"]["zh"],
                "limits": {v: x for v in p["variants"] if (x := limits(c, v)) is not None},
            }
            for c in p["ctqs"]
        ]
        with self._lock:
            versions = [v.summary() for v in reversed(self.history[code])]
        return {
            "code": code,
            "label": p["label"],
            "label_zh": p["label_zh"],
            "variants": p["variants"],
            "version": now.version,
            "items": items,
            "versions": versions,
            "trial": self.progress(code) if p.get("trial") else None,
        }

    # ------------------------------------------------------------------ changing
    def _results(self, register: Path, sample: Sample) -> dict[str, dict[str, Any]]:
        state = CaseState(choice=sample.choice, confirmed_at=datetime(2026, 1, 1, tzinfo=UTC))
        done = assess_case("SAMPLE", sample.path, register, state, DataOrigin.SYNTHETIC)
        out = {}
        for f in done.findings:
            d = f.as_dict()
            read = d.get("extraction") or {}
            out[f.ctq_id] = {
                "outcome": d["outcome"],
                "reason": d["reason"],
                "value": read.get("value"),
                "status": read.get("status"),
            }
        return out

    def _try(self, code: str, payload: dict[str, Any], changed: list[str]) -> dict[str, Any]:
        """Old and new settings on every sample document; a name can also affect others."""
        with self._lock:
            families = {k: h[-1].payload for k, h in self.history.items()}
            old = self.register
        new = self._write({**families, code: payload})
        effects, documents = [], 0
        for sample in self.samples.values():
            family = sample.choice.family
            variants = [
                (f.get(family) or {"variants": {}})["variants"]
                for f in (families, {**families, code: payload})
            ]
            if any(sample.choice.variant not in v for v in variants):
                continue  # an example of a material that is not set up here
            documents += family == code
            before, after = self._results(old, sample), self._results(new, sample)
            if (was := self._guess(old, sample)) != (now := self._guess(new, sample)):
                before, after = {**before, "MATERIAL": was}, {**after, "MATERIAL": now}
            effects += [
                {
                    "file": sample.path.name,
                    "ctq_id": k,
                    "before": before[k]["outcome"],
                    "after": after[k]["outcome"],
                    "edited": k in changed,
                }
                for k in before
                if before[k] != after[k]
            ]
        return {
            "changed": changed,
            "documents": documents,
            "effects": effects,
            "blocked": any(not e["edited"] for e in effects),
        }

    @staticmethod
    def _guess(register: Path, sample: Sample) -> dict[str, str]:
        """The material the system would propose for this document."""
        guess = detect_material(cached_document(sample.path), load_register(register))
        return {"outcome": " / ".join(guess.proposed)}

    def create(self, code: str, payload: dict[str, Any], why: str, who: str) -> dict[str, Any]:
        """The first version of a new material. It always starts in trial mode."""
        with self._lock:
            if code in self.history:
                raise ApiError(409, "setup_exists", "This material already exists")
            payload = {**payload, "trial": True}
            if self._try(code, payload, [c["ctq_id"] for c in payload["ctqs"]])["blocked"]:
                raise ApiError(409, "setting_side_effect", "Another material would be affected")
            try:
                self.versions.add(Version(code, 1, payload, why, who, datetime.now(UTC)))
            except Conflict:
                self.reload()
                raise ApiError(409, "setup_exists", "This material already exists") from None
            self.reload()
            return self.view(code)

    # ------------------------------------------------------------------ trial mode
    def signed(self, sha256: str, state: CaseState, result: Assessment) -> None:
        """Keep what a finished review says about the rules' readings, not the document."""
        if state.choice is None or state.choice.family not in self.history:
            return
        if not self.current(state.choice.family).payload.get("trial"):
            return
        items = {}
        for f in result.findings:
            action = (state.reviews.get(f.ctq_id) or {}).get("action")
            read = f.extraction is not None and f.extraction.status == "STATED"
            if read and action in ("CONFIRM", "CORRECT"):
                items[f.ctq_id] = action == "CONFIRM"
        supplier = digest(actor_key(state.supplier or ""))[:16]  # only counted, so no name
        line = {"sha256": sha256, "supplier": supplier, "items": items}
        name = f"trial-{state.choice.family}"
        with self._lock:  # the same document counts once
            rows = [r for r in self.notes.read(name) if r["sha256"] != sha256]
            self.notes.write(name, [*rows, line])

    def progress(self, code: str) -> dict[str, Any]:
        """How far the trial is; the numbers are PROVISIONAL (ADR-046)."""
        lines = self.notes.read(f"trial-{code}")
        documents = {x["sha256"]: x for x in lines}  # the same document counts once
        readings = [ok for x in documents.values() for ok in x["items"].values()]
        critical = [
            c["ctq_id"]
            for c in self.current(code).payload["ctqs"]
            if c["criticality"] == "CRITICAL" and c["kind"] != "ATTESTATION"
        ]
        counts = [sum(i in x["items"] for x in documents.values()) for i in critical]
        last = readings[-TRIAL["readings"] :]
        out = {
            "documents": len(documents),
            "suppliers": len({x["supplier"] for x in documents.values()}),
            "readings": len(readings),
            "wrong": sum(not ok for ok in last),
            "critical": min(counts, default=TRIAL["critical"]),
        }
        done = out["wrong"] == 0 and all(out[k] >= need for k, need in TRIAL.items())
        return {**out, "needed": TRIAL, "can_finish": done}

    def finish_trial(self, code: str, expected: int, why: str, who: str) -> dict[str, Any]:
        with self._lock:
            now = self._expect(code, expected)
            if not now.payload.get("trial"):
                raise SettingError("setting_same", "this material is not in trial mode")
            if not self.progress(code)["can_finish"]:
                raise ApiError(409, "trial_not_enough", "There are not enough reviewed documents")
            payload = {k: v for k, v in now.payload.items() if k != "trial"}
            self._add(now, payload, why, who, None)
            return self.view(code)

    def _expect(self, code: str, expected: int) -> Version:
        now = self.current(code)
        if now.version != expected:
            raise ApiError(409, "setting_changed", "Someone changed this material; reload it")
        return now

    def check(self, code: str, expected: int, edits: list[ItemEdit]) -> dict[str, Any]:
        now = self._expect(code, expected)
        payload, changed = edited(now.payload, edits)
        if not changed:
            raise SettingError("setting_same", "nothing was changed")
        return self._try(code, payload, changed)

    def _add(
        self, now: Version, payload: dict[str, Any], why: str, who: str, old: int | None
    ) -> None:
        new = Version(now.material, now.version + 1, payload, why, who, datetime.now(UTC), old)
        try:
            self.versions.add(new)
        except Conflict:
            self.reload()
            raise ApiError(409, "setting_changed", "Someone changed this material") from None
        self.reload()

    def save(
        self, code: str, expected: int, edits: list[ItemEdit], why: str, who: str
    ) -> dict[str, Any]:
        with self._lock:
            now = self._expect(code, expected)
            payload, changed = edited(now.payload, edits)
            if not changed:
                raise SettingError("setting_same", "nothing was changed")
            if self._try(code, payload, changed)["blocked"]:
                raise ApiError(409, "setting_side_effect", "Another item would be read differently")
            self._add(now, payload, why, who, None)
            return self.view(code)

    def restore(self, code: str, expected: int, version: int, why: str, who: str) -> dict[str, Any]:
        with self._lock:
            now = self._expect(code, expected)
            old = next((v for v in self.history[code] if v.version == version), None)
            if old is None or old.payload == now.payload:
                raise SettingError("setting_same", "this version is already in use")
            if now.payload.get("trial") != old.payload.get("trial"):
                old = replace(old, payload={**old.payload, "trial": True})  # back to the trial
            self._add(now, old.payload, why, who, version)
            return self.view(code)


# --------------------------------------------------------------------------------- routes


def _service(env: Env) -> AdminService | None:
    admin: AdminService | None = env.admin
    return admin


def _visitor(env: Env) -> str:
    return env.store.root.parent.name  # the hash of the visitor's cookie


Admin = Annotated[AdminService | None, Depends(_service)]
Visitor = Annotated[str, Depends(_visitor)]


def _configured(admin: Admin) -> AdminService:
    if admin is None:
        raise ApiError(503, "admin_not_configured", "The material settings are not available")
    return admin


def _open(admin: Annotated[AdminService, Depends(_configured)], visitor: Visitor) -> AdminService:
    if admin.password is not None and admin.password.until(visitor) is None:
        raise ApiError(403, "admin_locked", "Enter the administrator password first")
    return admin


Known = Annotated[AdminService, Depends(_configured)]
Unlocked = Annotated[AdminService, Depends(_open)]
admin_router = APIRouter(prefix="/spec/admin", tags=["spec-admin"], dependencies=[Depends(access)])


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=200, repr=False)


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    items: list[ItemEdit] = Field(min_length=1, max_length=60)


Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class SaveIn(CheckIn):
    actor: Name
    reason: Reason


class FinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    actor: Name
    reason: Reason


class RestoreIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    version: int = Field(ge=1)
    actor: Name
    reason: Reason


def _status(admin: AdminService | None, visitor: str) -> dict[str, Any]:
    if admin is None or admin.password is None:
        return {"configured": admin is not None, "unlocked": admin is not None, "until": None}
    until = admin.password.until(visitor)
    return {"configured": True, "unlocked": until is not None, "until": until}


def _with_password(admin: AdminService) -> PasswordGate:
    if admin.password is None:
        raise ApiError(404, "not_found", "There is no password here")
    return admin.password


@admin_router.get("")
def status(admin: Admin, visitor: Visitor) -> dict[str, Any]:
    return _status(admin, visitor)


@admin_router.post("/unlock")
def unlock(admin: Known, visitor: Visitor, body: PasswordIn) -> dict[str, Any]:
    _with_password(admin).unlock(visitor, body.password)
    return _status(admin, visitor)


@admin_router.post("/lock")
def lock(admin: Known, visitor: Visitor) -> dict[str, Any]:
    _with_password(admin).lock(visitor)
    return _status(admin, visitor)


@admin_router.get("/materials")
def materials(admin: Unlocked) -> list[dict[str, Any]]:
    return admin.overview()


@admin_router.post("/examples")
def add_examples(admin: Unlocked) -> list[dict[str, Any]]:
    admin.add_examples()
    return admin.overview()


@admin_router.get("/export")
def export(admin: Unlocked) -> dict[str, Any]:
    return admin.export()


@admin_router.delete("/materials")
def clear(admin: Unlocked) -> list[dict[str, Any]]:
    admin.clear()
    return admin.overview()


@admin_router.get("/materials/{code}")
def material(admin: Unlocked, code: str) -> dict[str, Any]:
    return admin.view(code)


@admin_router.post("/materials/{code}/check")
def check(admin: Unlocked, code: str, body: CheckIn) -> dict[str, Any]:
    return admin.check(code, body.expected_version, body.items)


@admin_router.post("/materials/{code}")
def save(admin: Unlocked, code: str, body: SaveIn) -> dict[str, Any]:
    return admin.save(code, body.expected_version, body.items, body.reason, body.actor)


@admin_router.post("/materials/{code}/restore")
def restore(admin: Unlocked, code: str, body: RestoreIn) -> dict[str, Any]:
    return admin.restore(code, body.expected_version, body.version, body.reason, body.actor)


@admin_router.post("/materials/{code}/finish-trial")
def finish_trial(admin: Unlocked, code: str, body: FinishIn) -> dict[str, Any]:
    return admin.finish_trial(code, body.expected_version, body.reason, body.actor)
