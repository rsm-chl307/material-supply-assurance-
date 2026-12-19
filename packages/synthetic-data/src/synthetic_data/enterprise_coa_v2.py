"""Linked lot COAs and expected outcomes for the synthetic SPEC v2 benchmark.

The benchmark set contains, in one new directory:

* ``specs/``: the v2 SPEC drafts exactly as ``build_enterprise_specs`` writes them;
* ``coa/``: per profile ``COAS_PER_PROFILE`` lot certificates (alternating PDF / XLSX);
* ``truth/``: the authored structured reading of every control row
  (``enterprise_spec_v2_structure.json``) and, per COA, the injected defect plus the expected
  outcome of every structured requirement and of the lot verdict;
* ``manifest.json``: versions, seed, catalogue hashes and SHA-256 of every file.

Expected outcomes are derived here from the generator's own knowledge of what it injected
(``expected_outcome`` rules below). The Spec Compliance module never imports this package.
Everything is SYNTHETIC and ``DRAFT_SYNTHETIC_NOT_APPROVED``: the set validates parsers and a
deterministic rule pipeline against known, injected defects. It establishes no real-world
extraction or compliance accuracy and no buyer authority.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.writer.excel import ExcelWriter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.render_xlsx import normalise_zip
from synthetic_data.enterprise_specs import (
    PROFILE_VERSION,
    PROFILES,
    Profile,
    build_enterprise_specs,
)
from synthetic_data.rng import rng_for

BENCHMARK_VERSION = "2.0.0"
COAS_PER_PROFILE = 24
STATUS = "DRAFT_SYNTHETIC_NOT_APPROVED"
DISCLAIMER = "SYNTHETIC LOT CERTIFICATE - ASSUMPTION-BASED TEST FIXTURE; NOT A REAL SUPPLIER COA"
STRUCTURE_PATH = Path(__file__).with_name("enterprise_spec_v2_structure.json")
BASE_DATE = date(2026, 3, 2)
SISTER = {
    "GL-FRONT": "GL-REAR",
    "GL-REAR": "GL-FRONT",
    "FILM-POE": "FILM-EPE",
    "FILM-EPE": "FILM-POE",
}
DEFECTS = (
    "OUT_OF_SPEC",
    "BOUNDARY_VALUE",
    "ALT_UNIT",
    "MISSING_UNIT",
    "MISSING_ROW",
    "METHOD_MISSING",
    "METHOD_REVISION_MISMATCH",
    "DRAWING_REVISION_MISMATCH",
    "PROFILE_CONFUSION",
    "MISSING_CRITICAL_EVIDENCE",
    "INFORMATIONAL_AS_PASS",
    "NONCONFORMING_ATTESTATION",
)
# Alternative spellings of the same quantity: (target unit, multiplier from the spec unit).
ALT_UNITS: dict[str, tuple[str, Decimal]] = {
    "mm": ("um", Decimal(1000)),
    "um": ("mm", Decimal("0.001")),
    "ppm": ("%", Decimal("0.0001")),
    "g/cm3": ("kg/m3", Decimal(1000)),
    "m": ("mm", Decimal(1000)),
    "MPa": ("kPa", Decimal(1000)),
    "mohm": ("ohm", Decimal("0.001")),
    "Mohm": ("kohm", Decimal(1000)),
}
JUDGED = ("NUMERIC", "CATEGORICAL", "ATTESTATION")
# Expected outcome rules, applied in this precedence order per structured requirement.
EXPECTED_OUTCOME_RULES: tuple[tuple[str, str, str], ...] = (
    ("applicability mismatch (document)", "verdict FAIL", "APPLICABILITY_MISMATCH"),
    ("INFORMATIONAL row", "INFORMATIONAL", "INFORMATIONAL_NOT_JUDGED"),
    ("HOLD row (controlled reference absent)", "NEEDS_REVIEW", "HOLD_CONTROLLED_REFERENCE"),
    ("row absent from COA", "UNKNOWN", "MISSING_VALUE"),
    ("drawing revision differs and row needs drawing", "NEEDS_REVIEW", "DRAWING_REVISION_MISMATCH"),
    ("method blank", "NEEDS_REVIEW", "METHOD_MISSING"),
    ("method id/revision differs", "NEEDS_REVIEW", "METHOD_MISMATCH"),
    ("evidence reference blank", "NEEDS_REVIEW", "EVIDENCE_MISSING"),
    ("unit blank on numeric row", "NEEDS_REVIEW", "UNIT_MISSING"),
    ("numeric below / above limits", "FAIL", "BELOW_LOWER / ABOVE_UPPER"),
    ("numeric within limits (alternative unit allowed)", "PASS", "WITHIN_LIMITS"),
    ("categorical allowed / not allowed", "PASS / FAIL", "ALLOWED / NOT_ALLOWED"),
    ("attestation CONFORMS / NONCONFORMING", "PASS / FAIL", "ATTESTED / NOT_CONFORMING"),
)


def load_structure() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(STRUCTURE_PATH.read_text("utf-8"))
    return data


def validate_structure(structure: dict[str, Any], profiles: tuple[Profile, ...] = PROFILES) -> None:
    """Every control row has at least one structured reading and nothing else."""
    if structure.get("evidence_class") != "SYNTHETIC":
        raise ValueError("structure must be SYNTHETIC")
    for profile in profiles:
        rows = structure["profiles"].get(profile.code)
        if not rows:
            raise ValueError(f"{profile.code}: no structure")
        clauses = {c.clause: c for c in profile.controls}
        if {r["clause"] for r in rows} != set(clauses):
            raise ValueError(f"{profile.code}: structure does not cover every clause")
        for row in rows:
            control = clauses[row["clause"]]
            if row["method"] != control.method or row["criticality"] != control.criticality:
                raise ValueError(f"{profile.code} {row['key']}: method/criticality drift")
            if (row["kind"] == "INFORMATIONAL") != (control.criticality == "INFORMATIONAL"):
                raise ValueError(f"{profile.code} {row['key']}: informational mismatch")


# ------------------------------------------------------------------------------ values


def _places(text: str) -> int:
    d = Decimal(text)
    exp = d.as_tuple().exponent
    return max(0, -exp) if isinstance(exp, int) else 0


def _fmt(value: Decimal, places: int) -> str:
    return f"{value:.{places}f}"


def _sci(value: Decimal) -> str:
    mantissa = value / Decimal(10) ** (value.adjusted())
    return f"{mantissa:.1f}E{value.adjusted()}"


def _value(row: dict[str, Any], mode: str, rng: random.Random) -> str:
    """A result string in the spec unit: ``good``, ``boundary`` or ``out``."""
    kind = row["value_kind"]
    big = row.get("lower", "").upper().find("E") >= 0
    if kind == "NOMINAL_TOL":
        n, t = Decimal(row["nominal"]), Decimal(row["tol_plus"])
        p = max(_places(row["nominal"]), _places(row["tol_plus"])) + 1
        if mode == "boundary":
            return _fmt(n + t, p)
        if mode == "out":
            return _fmt(n + t * Decimal("1.5"), p)
        return _fmt(n + t * Decimal(str(round(rng.uniform(-0.6, 0.6), 2))), p)
    if kind == "MIN":
        lo = Decimal(row["lower"])
        if mode == "boundary":
            return str(row["lower"])
        factor = Decimal("0.9") if mode == "out" else Decimal(str(round(rng.uniform(1.03, 1.2), 3)))
        if big:
            return _sci(lo * factor * (Decimal(3) if mode == "good" else Decimal(1)))
        return _fmt(lo * factor, _places(row["lower"]) + 1)
    if kind == "MAX":
        hi = Decimal(row["upper"])
        if mode == "boundary":
            return str(row["upper"])
        factor = Decimal("1.2") if mode == "out" else Decimal(str(round(rng.uniform(0.3, 0.9), 3)))
        return _fmt(hi * factor, _places(row["upper"]) + 1)
    lo, hi = Decimal(row["lower"]), Decimal(row["upper"])
    p = max(_places(row["lower"]), _places(row["upper"])) + 1
    if mode == "boundary":
        return str(row["upper"])
    if mode == "out":
        return _fmt(hi + (hi - lo) * Decimal("0.25"), p)
    mid = (lo + hi) / 2
    return _fmt(mid + (hi - lo) / 2 * Decimal(str(round(rng.uniform(-0.7, 0.7), 2))), p)


# ------------------------------------------------------------------------------ COA model


@dataclass
class CoaRow:
    key: str
    characteristic: str
    method: str
    result: str
    unit: str
    evidence: str


@dataclass
class Coa:
    coa_id: str
    profile: str  # profile the certificate declares
    evaluated_against: str  # profile of the purchase order / applicable SPEC
    defect: str | None
    doc_format: str
    issued: date
    metadata: dict[str, str]
    rows: list[CoaRow] = field(default_factory=list)
    expected_rows: dict[str, dict[str, str]] = field(default_factory=dict)
    expected_verdict: str = "PASS"
    defect_target: str | None = None


def _base_rows(
    profile: Profile, rows: list[dict[str, Any]], coa_id: str, rng: random.Random
) -> list[CoaRow]:
    chars = {c.clause: c.characteristic for c in profile.controls}
    out: list[CoaRow] = []
    for row in rows:
        kind = row["kind"]
        if kind == "NUMERIC":
            result, unit = _value(row, "good", rng), row["unit"]
        elif kind == "CATEGORICAL":
            result, unit = row["allowed_values"][0], ""
        elif kind == "INFORMATIONAL":
            result, unit = "REPORTED", ""
        else:  # ATTESTATION and HOLD: the supplier declares conformance
            result, unit = "CONFORMS", ""
        out.append(
            CoaRow(
                key=row["key"],
                characteristic=chars[row["clause"]],
                method=row["method"],
                result=result,
                unit=unit,
                evidence=f"EV-{coa_id}-{row['key']}",
            )
        )
    return out


def _pick(rng: random.Random, rows: list[dict[str, Any]], **cond: Any) -> dict[str, Any] | None:
    def ok(r: dict[str, Any]) -> bool:
        for key, want in cond.items():
            if key == "kinds":
                if r["kind"] not in want:
                    return False
            elif key == "critical":
                if (r["criticality"] == "CRITICAL") is not want:
                    return False
            elif key == "alt_unit":
                if r.get("unit") not in ALT_UNITS or r.get("drawing_relative"):
                    return False
            elif r.get(key) != want:
                return False
        return True

    eligible = [r for r in rows if ok(r)]
    return rng.choice(eligible) if eligible else None


def _effective_defect(defect: str, code: str, rows: list[dict[str, Any]]) -> str:
    if defect == "PROFILE_CONFUSION" and code not in SISTER:
        return "OUT_OF_SPEC"
    if defect == "INFORMATIONAL_AS_PASS" and not any(r["kind"] == "INFORMATIONAL" for r in rows):
        return "MISSING_CRITICAL_EVIDENCE"
    return defect


def expected_outcome(
    row: dict[str, Any], coa_row: CoaRow | None, drawing_ok: bool, numeric: str | None
) -> tuple[str, str]:
    """The generator-side oracle for one structured requirement (see EXPECTED_OUTCOME_RULES)."""
    kind = row["kind"]
    if kind == "INFORMATIONAL":
        return "INFORMATIONAL", "INFORMATIONAL_NOT_JUDGED"
    if kind == "HOLD":
        return "NEEDS_REVIEW", "HOLD_CONTROLLED_REFERENCE"
    if coa_row is None:
        return "UNKNOWN", "MISSING_VALUE"
    if row["requires_drawing"] and not drawing_ok:
        return "NEEDS_REVIEW", "DRAWING_REVISION_MISMATCH"
    if not coa_row.method:
        return "NEEDS_REVIEW", "METHOD_MISSING"
    if coa_row.method != row["method"]:
        return "NEEDS_REVIEW", "METHOD_MISMATCH"
    if not coa_row.evidence:
        return "NEEDS_REVIEW", "EVIDENCE_MISSING"
    if kind == "NUMERIC":
        if not coa_row.unit:
            return "NEEDS_REVIEW", "UNIT_MISSING"
        if numeric == "out":
            below = row["value_kind"] == "MIN"
            return "FAIL", "BELOW_LOWER" if below else "ABOVE_UPPER"
        return "PASS", "WITHIN_LIMITS"
    if kind == "CATEGORICAL":
        ok = coa_row.result in row["allowed_values"]
        return ("PASS", "ALLOWED") if ok else ("FAIL", "NOT_ALLOWED")
    if coa_row.result == "CONFORMS":
        return "PASS", "ATTESTED"
    return "FAIL", "NOT_CONFORMING"


def _verdict(rows: dict[str, dict[str, str]]) -> str:
    outcomes = {r["outcome"] for r in rows.values()}
    if "FAIL" in outcomes:
        return "FAIL"
    if outcomes & {"UNKNOWN", "NEEDS_REVIEW"}:
        return "NEEDS_REVIEW"
    return "PASS"


def build_coa(profile: Profile, index: int, structure: dict[str, Any], seed: int) -> Coa:
    by_code = {p.code: p for p in PROFILES}
    rows = structure["profiles"][profile.code]
    coa_id = f"SYN-COA2-{profile.code}-{index + 1:03d}"
    rng = rng_for(seed, "coa-v2", coa_id)
    defect = None if index % 2 == 0 else _effective_defect(DEFECTS[index // 2], profile.code, rows)
    declared = by_code[SISTER[profile.code]] if defect == "PROFILE_CONFUSION" else profile
    declared_rows = structure["profiles"][declared.code]
    doc_format = "pdf" if (index // 2) % 2 == 0 else "xlsx"
    issued = BASE_DATE + timedelta(days=index)
    drawing = declared.drawing
    if defect == "DRAWING_REVISION_MISMATCH":
        drawing = drawing.replace("Rev A", "Rev B")
    family_code = profile.code.split("-")[0]
    metadata = {
        "COA": coa_id,
        "Specification": f"SYN-SPEC2-{declared.code} Rev A",
        "Variant": declared.variant,
        "Drawing": drawing,
        "Module BOM": declared.bom,
        "Supplier": f"SYN-SUP-{family_code}-01",
        "Lot": f"LOT-{profile.code}-{index + 1:03d}",
        "Issued": issued.isoformat(),
        "Status": STATUS,
    }
    coa = Coa(coa_id, declared.code, profile.code, defect, doc_format, issued, metadata)
    coa.rows = _base_rows(declared, declared_rows, coa_id, rng)
    if defect == "PROFILE_CONFUSION":
        coa.expected_verdict = "FAIL"
        return coa

    numeric_mode: dict[str, str] = {}
    by_key = {r.key: r for r in coa.rows}
    target: dict[str, Any] | None = None
    if defect in ("OUT_OF_SPEC", "BOUNDARY_VALUE", "MISSING_UNIT"):
        target = _pick(rng, rows, kinds=("NUMERIC",))
        assert target is not None
        if defect == "MISSING_UNIT":
            by_key[target["key"]].unit = ""
        else:
            mode = "out" if defect == "OUT_OF_SPEC" else "boundary"
            numeric_mode[target["key"]] = mode
            by_key[target["key"]].result = _value(target, mode, rng)
    elif defect == "ALT_UNIT":
        target = _pick(rng, rows, kinds=("NUMERIC",), alt_unit=True)
        assert target is not None
        cell = by_key[target["key"]]
        unit, factor = ALT_UNITS[target["unit"]]
        value = Decimal(cell.result) * factor
        cell.result, cell.unit = format(value.normalize(), "f"), unit
    elif defect == "MISSING_ROW":
        target = _pick(rng, rows, kinds=JUDGED, critical=True)
        assert target is not None
        coa.rows = [r for r in coa.rows if r.key != target["key"]]
    elif defect in ("METHOD_MISSING", "METHOD_REVISION_MISMATCH"):
        target = _pick(rng, rows, kinds=JUDGED)
        assert target is not None
        cell = by_key[target["key"]]
        cell.method = "" if defect == "METHOD_MISSING" else cell.method.replace("Rev A", "Rev B")
    elif defect == "MISSING_CRITICAL_EVIDENCE":
        target = _pick(rng, rows, kinds=JUDGED, critical=True)
        assert target is not None
        by_key[target["key"]].evidence = ""
    elif defect == "INFORMATIONAL_AS_PASS":
        target = _pick(rng, rows, kinds=("INFORMATIONAL",))
        assert target is not None
        by_key[target["key"]].result = "PASS"
    elif defect == "NONCONFORMING_ATTESTATION":
        target = _pick(rng, rows, kinds=("ATTESTATION",))
        assert target is not None
        by_key[target["key"]].result = "NONCONFORMING"
    coa.defect_target = target["key"] if target else None

    present = {r.key: r for r in coa.rows}
    drawing_ok = drawing == profile.drawing
    for row in rows:
        outcome, reason = expected_outcome(
            row, present.get(row["key"]), drawing_ok, numeric_mode.get(row["key"])
        )
        coa.expected_rows[row["key"]] = {"outcome": outcome, "reason": reason}
    coa.expected_verdict = _verdict(coa.expected_rows)
    return coa


# ------------------------------------------------------------------------------ rendering

COLUMNS = ("Key", "Characteristic", "Method / Rev", "Result", "Unit", "Evidence ref")


def _cells(row: CoaRow) -> tuple[str, ...]:
    return (row.key, row.characteristic, row.method, row.result, row.unit, row.evidence)


def _pdf(coa: Coa) -> bytes:
    pdfmetrics.registerFont(TTFont("MSAEnterpriseVera", "Vera.ttf"))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=(297 * mm, 210 * mm),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        invariant=1,
        title=coa.coa_id,
        author=GENERATOR_NAME,
    )
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = "MSAEnterpriseVera"
    normal.fontSize = 8
    normal.leading = 10
    small = normal.clone("coa-small")
    small.fontSize = 7
    small.leading = 9
    title = styles["Title"]
    title.fontName = "MSAEnterpriseVera"
    title.fontSize = 15
    story: list[object] = [
        Paragraph("CERTIFICATE OF ANALYSIS - SYNTHETIC LOT", title),
        Paragraph(DISCLAIMER, normal),
        Spacer(1, 4 * mm),
    ]
    for key, value in coa.metadata.items():
        story.append(Paragraph(f"<b>{key}:</b> {value}", normal))
    story.append(Spacer(1, 4 * mm))

    def esc(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    table_rows: list[list[object]] = [[Paragraph(c, small) for c in COLUMNS]]
    table_rows += [[Paragraph(esc(c), small) for c in _cells(r)] for r in coa.rows]
    table = Table(table_rows, colWidths=[45, 150, 110, 120, 60, 200], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buffer.getvalue()


def _xlsx(coa: Coa) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "COA"
    ws.cell(1, 1, DISCLAIMER)
    line = 2
    for key, value in coa.metadata.items():
        ws.cell(line, 1, key)
        ws.cell(line, 2, value)
        line += 1
    line += 1
    for col, name in enumerate(COLUMNS, 1):
        ws.cell(line, col, name).font = Font(bold=True)
    for row in coa.rows:
        line += 1
        for col, value in enumerate(_cells(row), 1):
            if value:
                cell = ws.cell(line, col, value)
                cell.data_type = "s"
    wb.properties.creator = GENERATOR_NAME
    wb.properties.lastModifiedBy = GENERATOR_NAME
    wb.properties.title = coa.coa_id
    wb.properties.description = DISCLAIMER
    wb.properties.created = datetime(2020, 1, 1)
    wb.properties.modified = datetime(2020, 1, 1)
    raw = io.BytesIO()
    ExcelWriter(wb, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED)).save()
    return normalise_zip(raw.getvalue())


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_coa_benchmark(out: Path, *, seed: int = 1) -> dict[str, Any]:
    """Write the v2 SPEC + linked COA benchmark into a new directory (never overwrites)."""
    structure = load_structure()
    validate_structure(structure)
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, object]] = {}
    counts: dict[str, int] = {}
    verdicts: dict[str, int] = {}
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".msa-coa-v2-") as temporary:
        staging = Path(temporary)
        spec_manifest = build_enterprise_specs(staging / "specs", seed=seed)
        (staging / "coa").mkdir()
        (staging / "truth").mkdir()
        truth_lines: list[str] = []
        for profile in PROFILES:
            for index in range(COAS_PER_PROFILE):
                coa = build_coa(profile, index, structure, seed)
                payload = _pdf(coa) if coa.doc_format == "pdf" else _xlsx(coa)
                rel = f"coa/{coa.coa_id}.{coa.doc_format}"
                (staging / rel).write_bytes(payload)
                files[rel] = {"bytes": len(payload), "sha256": _sha(payload)}
                counts[coa.defect or "CLEAN"] = counts.get(coa.defect or "CLEAN", 0) + 1
                verdicts[coa.expected_verdict] = verdicts.get(coa.expected_verdict, 0) + 1
                truth_lines.append(
                    json.dumps(
                        {
                            "coa_id": coa.coa_id,
                            "file": rel,
                            "format": coa.doc_format,
                            "declared_profile": coa.profile,
                            "evaluated_against": coa.evaluated_against,
                            "spec_document": f"specs/SYN-SPEC2-{coa.evaluated_against}",
                            "defect": coa.defect,
                            "defect_target": coa.defect_target,
                            "expected_verdict": coa.expected_verdict,
                            "expected_rows": coa.expected_rows,
                            "lot": coa.metadata["Lot"],
                            "evidence_class": "SYNTHETIC",
                        },
                        sort_keys=True,
                    )
                )
        truth_payloads = {
            "truth/coa_expected.jsonl": ("\n".join(truth_lines) + "\n").encode(),
            "truth/spec_structure.json": STRUCTURE_PATH.read_bytes(),
        }
        for rel, payload in truth_payloads.items():
            (staging / rel).write_bytes(payload)
            files[rel] = {"bytes": len(payload), "sha256": _sha(payload)}
        for name, meta in spec_manifest["files"].items():
            files[f"specs/{name}"] = meta
        manifest: dict[str, Any] = {
            "dataset_type": "enterprise_synthetic_spec_v2_coa_benchmark",
            "benchmark_version": BENCHMARK_VERSION,
            "status": STATUS,
            "evidence_class": "SYNTHETIC",
            "generator": GENERATOR_NAME,
            "generator_version": __version__,
            "profile_version": PROFILE_VERSION,
            "structure_version": structure["structure_version"],
            "seed": seed,
            "catalogue_sha256": spec_manifest["catalogue_sha256"],
            "structure_sha256": _sha(STRUCTURE_PATH.read_bytes()),
            "spec_manifest_sha256": _sha((staging / "specs" / "manifest.json").read_bytes()),
            "coas_per_profile": COAS_PER_PROFILE,
            "coas": sum(counts.values()),
            "structured_requirements": sum(len(v) for v in structure["profiles"].values()),
            "defect_counts": dict(sorted(counts.items())),
            "expected_verdicts": dict(sorted(verdicts.items())),
            "expected_outcome_rules": [
                {"condition": c, "outcome": o, "reason": r} for c, o, r in EXPECTED_OUTCOME_RULES
            ],
            "disclaimer": (
                "SYNTHETIC SPEC v2 drafts and lot certificates with injected, known defects. "
                "Validates parsing and deterministic rules only; no real-world accuracy, no "
                "buyer approval, not expert-reviewed."
            ),
            "files": dict(sorted(files.items())),
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
        staging.rename(out)
    return manifest
