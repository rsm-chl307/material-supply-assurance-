"""Folder with documents and stored AI replies for looking at the second design on this computer.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/build_spec_local_demo.py OUT LABELS=REPLIES [...] \
        --register REGISTER --docs ID [ID ...]

LABELS is a folder of labelled public documents (``truth.jsonl`` and ``docs/``), REPLIES the
stored replies of the paid run on them. Nothing is called: a document without a stored reply is
refused. OUT belongs under the git-ignored ``data/processed``. The documents belong to others:
they are marked PUBLIC_PROXY, and the service refuses such samples on Cloud Run (ADR-061).

One more document, ``two-readings``, is SYNTHETIC with a reply written by hand, because in none
of the stored replies do the rules and the AI differ. It shows the screen, not the model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from spec_compliance.assessment.products import extract_own
from spec_compliance.llm_fallback import Job, ModelConfig, ReplyStore
from spec_compliance.llm_fallback.combined import prepare
from spec_compliance.llm_fallback.fields_request import FieldAnswer
from spec_compliance.llm_fallback.request import BuiltRequest, row_id
from spec_compliance.v3.extract import Query
from spec_compliance.v3.reader import Document, read_document

CONFIG = ModelConfig(model="gpt-6-luna")
TWO = "two-readings"
TWO_CHOICE = {
    "family": "ISOPROPANOL",
    "variant": "STANDARD",
    "genre": "SUPPLIER_QUALITY_SPEC",
    "product": "IPA-TEST-1",
    "lot": None,
}
TWO_ROWS = [
    ["Property", "Unit", "Guaranteed value"],
    ["Purity", "%", "min. 99.8"],
    ["Water content", "%", "max. 0.10"],
    ["Acidity as acetic acid", "%", "max. 0.002"],
    ["Alkalinity as ammonia", "%", "max. 0.001"],
    ["Appearance", "-", "clear liquid"],
]
# What the hand-written reply says: item -> (words of the row, limit, number, name in the document).
TWO_SAYS = {
    "IP.PURITY": ("Purity", "MIN", "99.8", "Purity"),  # the same as the rules
    "IP.ACIDITY": (
        "Alkalinity",
        "MAX",
        "0.001",
        "Alkalinity as ammonia",
    ),  # the wrong row
    # The water content is left out: only the rules read it.
}


def request(doc: Document, register: Path, choice: dict[str, Any]) -> BuiltRequest:
    query = Query(
        {choice["family"]: choice["variant"]},
        choice["product"],
        choice["genre"],
        choice["lot"],
    )
    made = prepare(Job(doc, query, tuple(extract_own(doc, register, query))), register, CONFIG)
    if isinstance(made, str) or made[3] is None:
        raise SystemExit(f"{doc.path}: nothing to ask")
    return made[3]


def two_readings(out: Path, register: Path) -> None:
    path = out / f"{TWO}.pdf"
    style = getSampleStyleSheet()
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)])
    SimpleDocTemplate(str(path), pagesize=A4, invariant=1).build(
        [
            Paragraph("Isopropyl alcohol IPA-TEST-1", style["Title"]),
            Paragraph("Product specification. SYNTHETIC test document.", style["Normal"]),
            Table(TWO_ROWS, colWidths=[200, 60, 160], style=grid, spaceBefore=16),
        ]
    )
    doc = read_document(path)
    built = request(doc, register, TWO_CHOICE)
    items = []
    for c in json.loads(register.read_text("utf-8"))["families"][TWO_CHOICE["family"]]["ctqs"]:
        if c["kind"] not in ("NUMERIC", "CATEGORICAL"):
            continue
        answer: dict[str, Any] = dict.fromkeys(FieldAnswer.model_fields)
        answer |= {"item_id": c["ctq_id"], "answer": "NOT_STATED"}
        if says := TWO_SAYS.get(c["ctq_id"]):
            words, kind, number, name = says
            row = next(r for r in doc.rows if r.cells and r.cells[0].startswith(words))
            answer |= {
                "answer": "STATED",
                "kind": kind,
                "row_id": row_id(row),
                "values": [{"text": number, "column": 3}],
                "name_text": name,
                "limit_text": "min." if kind == "MIN" else "max.",
                "unit_text": "%",
                "worth": "GUARANTEE",
                "worth_text": "Guaranteed value",
            }
        items.append(answer)
    if problem := ReplyStore(out / "ai_replies").save(built.key, json.dumps({"statements": [], "items": items})):
        raise SystemExit(problem)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("sources", nargs="+", help="LABELS=REPLIES")
    ap.add_argument("--docs", nargs="+", required=True)
    ap.add_argument("--register", type=Path, required=True)
    args = ap.parse_args()
    out: Path = args.out
    if out.exists():
        raise SystemExit(f"{out} exists; name a new folder")
    (out / "ai_replies").mkdir(parents=True)
    register = out / "ctq_register.json"
    shutil.copyfile(args.register, register)

    found: dict[str, tuple[Path, Path, dict[str, Any]]] = {}
    for source in args.sources:
        labels, replies = map(Path, source.split("=", 1))
        for line in (labels / "truth.jsonl").read_text("utf-8").splitlines():
            rec = json.loads(line)
            found[rec["doc_id"]] = (labels / rec["file"], replies, rec)
    samples = []

    def add(name: str, path: Path, choice: dict[str, Any], origin: str) -> None:
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        entry = {"id": name, "group": "standard", "file": path.name, "sha256": sha}
        samples.append(entry | {"origin": origin, "choice": choice})

    two_readings(out, register)
    add(TWO, out / f"{TWO}.pdf", TWO_CHOICE, "SYNTHETIC")
    for doc_id in args.docs:
        source_file, replies, rec = found[doc_id]
        path = out / f"{doc_id.lower()}{source_file.suffix}"
        shutil.copyfile(source_file, path)
        choice = {"family": rec["material"], "variant": rec["variant"]}
        choice |= {
            "genre": rec["document_type"],
            "product": rec["product"],
            "lot": rec.get("lot"),
        }
        key = request(read_document(path), register, choice).key
        if ReplyStore(replies).load(key)[0] is None:
            raise SystemExit(f"{doc_id}: no stored reply for this request")
        shutil.copyfile(ReplyStore(replies).path(key), ReplyStore(out / "ai_replies").path(key))
        add(doc_id.lower(), path, choice, "PUBLIC_PROXY")
    info = {
        "evidence_class": "PUBLIC_PROXY and SYNTHETIC, this computer only",
        "samples": samples,
    }
    (out / "samples.json").write_text(
        json.dumps(info, indent=1, ensure_ascii=False) + "\n", "utf-8"
    )
    print(f"{len(samples)} documents written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
