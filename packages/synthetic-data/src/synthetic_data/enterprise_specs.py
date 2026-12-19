"""Controlled, assumption-based synthetic material specifications (v2).

These are document fixtures, not approved purchasing limits or parser truth. Public
documents informed the *field selection* only; all limits and identifiers here are
invented. Keep the v1 SPEC/COA benchmark separately reproducible.
"""

from __future__ import annotations

import hashlib
import io
import json
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.writer.excel import ExcelWriter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.render_xlsx import normalise_zip

PROFILE_VERSION = "2.0.0"
DISCLAIMER = "SYNTHETIC DRAFT - ASSUMPTION-BASED; NOT AN APPROVED PURCHASING SPECIFICATION"
METHOD_REV = "A"
SOURCE_REVIEW = "docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md"


@dataclass(frozen=True)
class Control:
    clause: str
    section: str
    characteristic: str
    requirement: str
    applicability: str
    method: str
    condition: str
    sampling: str
    evidence: str
    criticality: Literal["CRITICAL", "MAJOR", "INFORMATIONAL"]
    basis: str = "SYNTHETIC_ASSUMPTION"
    approval_status: str = "DRAFT_SYNTHETIC_NOT_APPROVED"
    source_reference: str = "enterprise_spec_profiles.json"


@dataclass(frozen=True)
class Profile:
    code: str
    family: str
    variant: str
    role: str
    construction: str
    drawing: str
    bom: str
    storage: str
    packaging: str
    controls: tuple[Control, ...]


def _load_profiles() -> tuple[Profile, ...]:
    raw = json.loads(Path(__file__).with_name("enterprise_spec_profiles.json").read_text())
    return tuple(
        Profile(**{**item, "controls": tuple(Control(**row) for row in item["controls"])})
        for item in raw
    )


PROFILES = _load_profiles()


def validate_profiles(profiles: tuple[Profile, ...] = PROFILES) -> None:
    if len({p.code for p in profiles}) != len(profiles):
        raise ValueError("duplicate profile code")
    if len({p.family for p in profiles}) != 5:
        raise ValueError("all five material families required")
    for profile in profiles:
        if len(profile.controls) < 10:
            raise ValueError(f"{profile.code}: fewer than ten controls")
        if len({r.clause for r in profile.controls}) != len(profile.controls):
            raise ValueError(f"{profile.code}: duplicate clause")
        for row in profile.controls:
            if not all((row.applicability, row.method, row.condition, row.sampling, row.evidence)):
                raise ValueError(f"{profile.code} {row.clause}: incomplete control plan")
            if (
                row.basis != "SYNTHETIC_ASSUMPTION"
                or row.approval_status != "DRAFT_SYNTHETIC_NOT_APPROVED"
            ):
                raise ValueError(
                    f"{profile.code} {row.clause}: synthetic authority boundary violated"
                )
            if row.criticality == "INFORMATIONAL" and not any(
                word in row.requirement.lower()
                for word in ("report", "requires", "required", "await", "no automatic")
            ):
                raise ValueError(f"{profile.code} {row.clause}: informational row needs hold text")


def _spec(profile: Profile, seed: int) -> dict[str, Any]:
    return {
        "document_id": f"SYN-SPEC2-{profile.code}",
        "document_revision": "A",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "evidence_class": "SYNTHETIC",
        "assumption_basis": "Generator-defined assumptions; not copied supplier/customer limits",
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "profile_version": PROFILE_VERSION,
        "seed": seed,
        "family": profile.family,
        "variant": profile.variant,
        "scope_and_role": profile.role,
        "construction": profile.construction,
        "controlled_drawing": profile.drawing,
        "module_bom": profile.bom,
        "storage": profile.storage,
        "packaging": profile.packaging,
        "supplier_qualification": (
            "Supplier/site, manufacturing route and change approval are required before real use; "
            "no supplier is approved by this fixture."
        ),
        "lot_definition": (
            "One production batch and homogeneous material/configuration; split when formulation, "
            "tooling or process revision changes."
        ),
        "inspection_rule": (
            "Quarantine missing/ambiguous critical evidence; incoming QA disposition required. "
            "Synthetic sample counts are demonstration assumptions, not an AQL plan."
        ),
        "deviation_rule": (
            "Written deviation, affected lots, expiry and independent QA approval required; "
            "no automatic waiver."
        ),
        "change_control": (
            "Requalify construction, drawing/BOM, test method or production-site changes "
            "before release; retain old revisions for traceability."
        ),
        "approval": "NONE - requires buyer QA review and formal backend workflow before authority",
        "reference_for_field_selection": SOURCE_REVIEW,
        "controls": [asdict(row) for row in profile.controls],
    }


def _pdf(spec: dict[str, Any]) -> bytes:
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
        title=str(spec["document_id"]),
        author=GENERATOR_NAME,
    )
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = "MSAEnterpriseVera"
    normal.fontSize = 7
    normal.leading = 9
    small = normal.clone("enterprise-small")
    small.fontSize = 6
    small.leading = 8
    h = styles["Heading2"]
    h.fontName = "MSAEnterpriseVera"
    h.fontSize = 11
    title = styles["Title"]
    title.fontName = "MSAEnterpriseVera"
    title.fontSize = 16
    story: list[object] = [
        Paragraph("CONTROLLED MATERIAL SPECIFICATION - SYNTHETIC DRAFT", title),
        Paragraph(DISCLAIMER, normal),
        Spacer(1, 5 * mm),
    ]
    for label, key in (
        ("Document", "document_id"),
        ("Revision", "document_revision"),
        ("Family / variant", "family"),
        ("Scope", "scope_and_role"),
        ("Construction", "construction"),
        ("Drawing", "controlled_drawing"),
        ("Module BOM", "module_bom"),
        ("Approval", "approval"),
    ):
        value = f"{spec[key]} / {spec['variant']}" if key == "family" else spec[key]
        story.append(Paragraph(f"<b>{label}:</b> {value}", normal))
    for heading, key in (
        ("1. Supplier and lot controls", "supplier_qualification"),
        ("2. Lot and inspection policy", "lot_definition"),
        ("3. Incoming disposition", "inspection_rule"),
    ):
        story.append(KeepTogether([Paragraph(heading, h), Paragraph(str(spec[key]), normal)]))
    story.append(Paragraph("4. Characteristic and evidence control plan", h))
    headings = [
        "Clause / area",
        "Characteristic",
        "Synthetic requirement",
        "Applicability",
        "Method / Rev",
        "Condition",
        "Sampling",
        "Evidence",
        "Class",
    ]
    rows: list[list[object]] = [[Paragraph(x, small) for x in headings]]
    for row in spec["controls"]:
        assert isinstance(row, dict)
        rows.append(
            [
                Paragraph(
                    str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), small
                )
                for x in (
                    f"{row['clause']} {row['section']}",
                    row["characteristic"],
                    row["requirement"],
                    row["applicability"],
                    row["method"],
                    row["condition"],
                    row["sampling"],
                    row["evidence"],
                    row["criticality"],
                )
            ]
        )
    table = Table(rows, colWidths=[50, 80, 135, 75, 80, 130, 70, 90, 60], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(table)
    for heading, key in (
        ("5. Storage and packaging", "storage"),
        ("6. Deviation control", "deviation_rule"),
        ("7. Revision and change control", "change_control"),
    ):
        story.append(KeepTogether([Paragraph(heading, h), Paragraph(str(spec[key]), normal)]))
    story.extend(
        [
            Paragraph(f"<b>Packaging:</b> {spec['packaging']}", normal),
            Paragraph(
                f"<b>Basis:</b> {spec['assumption_basis']}; field selection: "
                f"{spec['reference_for_field_selection']}",
                normal,
            ),
        ]
    )
    doc.build(story)
    return buffer.getvalue()


def _xlsx(spec: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Control Plan"
    metadata = [
        (key.replace("_", " ").title(), value) for key, value in spec.items() if key != "controls"
    ]
    for line, (key, value) in enumerate(metadata, 1):
        ws.cell(line, 1, key)
        ws.cell(line, 2, str(value))
    header_line = len(metadata) + 2
    keys = list(Control.__dataclass_fields__)
    for col, key in enumerate(keys, 1):
        ws.cell(header_line, col, key.replace("_", " ").title())
        ws.cell(header_line, col).font = Font(bold=True)
        ws.cell(header_line, col).fill = PatternFill("solid", fgColor="D9E2F3")
        ws.column_dimensions[chr(64 + col)].width = 28 if col != 4 else 45
    for line, row in enumerate(spec["controls"], header_line + 1):
        assert isinstance(row, dict)
        for col, key in enumerate(keys, 1):
            cell = ws.cell(line, col, str(row[key]))
            cell.data_type = "s"
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[line].height = 44
    ws.column_dimensions["B"].width = 45
    ws.freeze_panes = f"A{header_line + 1}"
    final_column = chr(64 + len(keys))
    ws.auto_filter.ref = f"A{header_line}:{final_column}{header_line + len(spec['controls'])}"
    wb.properties.creator = GENERATOR_NAME
    wb.properties.lastModifiedBy = GENERATOR_NAME
    wb.properties.title = str(spec["document_id"])
    wb.properties.description = DISCLAIMER
    wb.properties.created = datetime(2020, 1, 1)
    wb.properties.modified = datetime(2020, 1, 1)
    raw = io.BytesIO()
    ExcelWriter(wb, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED)).save()
    return normalise_zip(raw.getvalue())


def build_enterprise_specs(out: Path, *, seed: int = 1) -> dict[str, Any]:
    """Write v2 documents into a new directory; never overwrite historical output."""
    validate_profiles()
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, object]] = {}
    catalogue = Path(__file__).with_name("enterprise_spec_profiles.json")
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".msa-spec-v2-") as temporary:
        staging = Path(temporary)
        for profile in PROFILES:
            spec = _spec(profile, seed)
            stem = f"SYN-SPEC2-{profile.code}"
            payloads = {
                f"{stem}.json": (json.dumps(spec, indent=2, sort_keys=True) + "\n").encode(),
                f"{stem}.pdf": _pdf(spec),
                f"{stem}.xlsx": _xlsx(spec),
            }
            for filename, payload in payloads.items():
                (staging / filename).write_bytes(payload)
                files[filename] = {
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
        manifest: dict[str, Any] = {
            "dataset_type": "enterprise_synthetic_spec_v2",
            "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
            "evidence_class": "SYNTHETIC",
            "generator_version": __version__,
            "profile_version": PROFILE_VERSION,
            "seed": seed,
            "catalogue_sha256": hashlib.sha256(catalogue.read_bytes()).hexdigest(),
            "families": sorted({p.family for p in PROFILES}),
            "profiles": len(PROFILES),
            "controls": sum(len(p.controls) for p in PROFILES),
            "assumption_basis": (
                "All values, identifiers, methods and sample sizes are invented; "
                "public sources informed field selection only"
            ),
            "source_review": SOURCE_REVIEW,
            "files": files,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
        staging.rename(out)
    return manifest
