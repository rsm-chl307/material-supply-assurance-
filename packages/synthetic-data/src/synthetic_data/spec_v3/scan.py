# ruff: noqa: RUF001  (deliberate full-width characters in the normaliser)
"""SPEC corpus v3 Phase C: scanned variants of digital documents (Owner approval 2026-12-20).

Each selected source PDF becomes two documents with the same truth facts:

* ``<id>-IMG``: page images only (no text layer), as from a scanner without OCR;
* ``<id>-OCR``: the same images with an invisible Tesseract text layer, as from a scanner with
  OCR. OCR errors are not injected; they are what Tesseract produces on the degraded image.

Pipeline per page: rasterise with pypdfium2 -> small rotation (PIL) -> Augraphy degradation
(seeded) -> greyscale JPEG-like image -> optional Tesseract word boxes -> reportlab PDF.

Selection (Owner answer 3a): every hard-tier PDF and about 20 % of realistic-tier PDFs, using
the ``heavy`` and ``light`` profiles. The digital originals stay in the source corpus, so every
scanned document has a digital twin for paired comparison.

Dependencies come from the optional ``scan`` extra (augraphy MIT, pytesseract Apache-2.0,
pypdfium2 BSD-3/Apache-2.0) and the system ``tesseract-ocr`` 5 package (Apache-2.0) with the
``eng``, ``chi_sim`` and ``chi_tra`` language data. Byte-identical output requires the same
Tesseract, Augraphy and OpenCV versions; the manifest records them.
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from importlib import metadata
from pathlib import Path
from typing import Any

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.rng import rng_for, select_ids
from synthetic_data.spec_v3 import CORPUS_VERSION, STATUS
from synthetic_data.spec_v3.render_pdf import runs

SCAN_DATASET_TYPE = "spec_corpus_v3_scan"
REALISTIC_RATE = 0.2
JPEG_QUALITY = 70
LANG = {"en": "eng", "zh+en": "eng+chi_sim", "zh-Hant+en": "eng+chi_tra"}


class ScanError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Profile:
    name: str
    dpi: int
    max_angle: float
    heavy: bool


PROFILES = {
    "light": Profile("light", 200, 0.6, False),
    "heavy": Profile("heavy", 150, 1.5, True),
}


def _deps() -> tuple[Any, Any, Any, Any, Any]:
    """Import the optional scan dependencies, failing with an actionable message."""
    try:
        import numpy as np
        import pypdfium2 as pdfium
        import pytesseract
        from augraphy import AugraphyPipeline, augmentations
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ScanError("scan dependencies missing: run `uv sync --extra scan`") from exc
    if shutil.which("tesseract") is None:  # pragma: no cover - depends on the environment
        raise ScanError("the tesseract-ocr system package is not installed")
    return np, pdfium, pytesseract, (AugraphyPipeline, augmentations), Image


def tool_versions() -> dict[str, str]:
    _, _, pytesseract, _, _ = _deps()
    out = {"tesseract": str(pytesseract.get_tesseract_version())}
    for pkg in ("augraphy", "opencv-python", "pypdfium2", "pytesseract", "numpy", "pillow"):
        out[pkg] = metadata.version(pkg)
    return out


def _pipeline(profile: Profile, seed: int) -> Any:
    _, _, _, (pipeline_cls, a), _ = _deps()
    ink = []
    post: list[Any] = [a.SubtleNoise(subtle_range=10)]
    if profile.heavy:
        ink = [a.InkBleed(intensity_range=(0.2, 0.4), kernel_size=(3, 3), severity=(0.2, 0.4))]
        post += [
            a.BadPhotoCopy(
                noise_type=2,
                noise_iteration=(1, 1),
                noise_value=(64, 128),
                noise_sparsity=(0.6, 0.8),
                noise_concentration=(0.1, 0.2),
            ),
            a.LowInkRandomLines(count_range=(3, 6)),
            a.Jpeg(quality_range=(35, 50)),
        ]
    else:
        post.append(a.Jpeg(quality_range=(60, 80)))
    paper = [a.NoiseTexturize(sigma_range=(2, 4), turbulence_range=(2, 4))]
    return pipeline_cls(ink_phase=ink, paper_phase=paper, post_phase=post, random_seed=seed)


def degrade(image: Any, profile: Profile, seed: int) -> Any:
    """Rotate slightly and degrade one greyscale page image (deterministic for a seed)."""
    np, _, _, _, pil = _deps()
    angle = rng_for(seed, "v3-scan-angle").uniform(-profile.max_angle, profile.max_angle)
    rotated = image.rotate(angle, resample=pil.BICUBIC, expand=False, fillcolor=255)
    # Augraphy caches its last 30 inputs in ./augraphy_cache; run it in a throwaway directory
    # so page images never land in the repository. None of the augmentations used here reads
    # that cache, so output does not depend on earlier pages.
    with tempfile.TemporaryDirectory(prefix="msa-augraphy-") as tmp, contextlib.chdir(tmp):
        out = _pipeline(profile, seed)(np.array(rotated))
    if out.ndim == 3:
        out = out[..., 0]
    return pil.fromarray(out.astype("uint8"), mode="L")


Word = tuple[str, int, int, int, int, int]  # text, left, top, width, height, line key


def ocr_words(image: Any, lang: str) -> list[Word]:
    """Tesseract words with pixel boxes (left, top, width, height) and a line key."""
    _, _, pytesseract, _, _ = _deps()
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # deterministic, single-threaded OCR
    data = pytesseract.image_to_data(
        image, lang=lang, config="--psm 3", output_type=pytesseract.Output.DICT
    )
    words: list[Word] = []
    for i, text in enumerate(data["text"]):
        text = text.strip()
        if text and float(data["conf"][i]) >= 0:
            line = (data["block_num"][i] * 1000 + data["par_num"][i]) * 1000 + data["line_num"][i]
            words.append(
                (
                    text,
                    int(data["left"][i]),
                    int(data["top"][i]),
                    int(data["width"][i]),
                    int(data["height"][i]),
                    int(line),
                )
            )
    return words


def _median(values: list[int]) -> float:
    ordered = sorted(values)
    return float(ordered[len(ordered) // 2])


def _scan_pdf(
    pages: list[tuple[Any, float, float, int]], words: list[list[Word]] | None, title: str
) -> bytes:
    """Images as pages; optional invisible OCR text on each word box.

    Font size and baseline come from the median word height and bottom of the Tesseract line,
    so noise-inflated boxes do not make one word tower over its neighbours.
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, invariant=1, pageCompression=1)
    c.setTitle(title)
    c.setAuthor("msa-synthetic-data (SYNTHETIC scan)")
    for n, (img, w_pt, h_pt, dpi) in enumerate(pages):
        c.setPageSize((w_pt, h_pt))
        jpeg = io.BytesIO()
        img.save(jpeg, format="JPEG", quality=JPEG_QUALITY)  # real scans are JPEG-compressed
        jpeg.seek(0)
        c.drawImage(ImageReader(jpeg), 0, 0, width=w_pt, height=h_pt)
        if words is not None:
            k = 72.0 / dpi
            lines: dict[int, list[Word]] = defaultdict(list)
            for wd in words[n]:
                lines[wd[5]].append(wd)
            line_geom = {
                key: (_median([w[4] for w in ws]), _median([w[2] + w[4] for w in ws]))
                for key, ws in lines.items()
            }
            for text, left, _top, ww, _hh, key in words[n]:
                hh, bottom = line_geom[key]
                size = max(4.0, hh * k * 0.85)
                x, y = left * k, h_pt - bottom * k + hh * k * 0.2
                try:
                    chunks = runs(text)
                except RuntimeError:
                    continue  # a glyph neither font shows: leave it out of the text layer
                natural = sum(float(pdfmetrics.stringWidth(t, f, size)) for f, t in chunks) or 1
                t = c.beginText(x, y)
                t.setTextRenderMode(3)  # invisible, as OCR layers are
                t.setHorizScale(max(10.0, min(400.0, 100.0 * ww * k / natural)))
                for font, chunk in chunks:
                    t.setFont(font, size)
                    t.textOut(chunk)
                c.drawText(t)
        c.showPage()
    c.save()
    return buf.getvalue()


# ------------------------------------------------------------------ truth helpers

_FW = str.maketrans("０１２３４５６７８９．，＞＜～", "0123456789.,><~")
_ALT = {"µm": Decimal(1000), "μm": Decimal(1000), "Ω": Decimal("0.001"), "kV": Decimal("0.001")}


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text.translate(_FW).replace(",", "."))


def fact_tokens(fact: dict[str, Any]) -> list[tuple[str, ...]]:
    """Value strings that must survive in a text layer for the fact to be recoverable."""
    if fact["status"] == "DELEGATED":
        return [(fact["delegated_to"],)]
    out: list[tuple[str, ...]] = []
    for key in ("lower", "upper", "nominal", "value"):
        v = fact.get(key)
        if not v:
            continue
        m = re.fullmatch(r"(-?[0-9.]+)E(-?[0-9]+)", v.upper())
        if m:
            out.append((m.group(1),))
            continue
        cands = [v]
        uw, unit = fact.get("unit_as_written"), fact.get("unit")
        factor = _ALT.get(uw or "")
        if uw == "mm" and unit == "um":
            factor = Decimal("0.001")
        if uw == "%" and unit == "ppm":
            factor = Decimal("0.0001")
        if factor is not None:
            with contextlib.suppress(InvalidOperation):
                cands.append(format((Decimal(v) * factor).normalize(), "f"))
        out.append(tuple(cands))
    if fact.get("allowed") and not out:
        out.append((fact["allowed"][0],))
    if not out and fact.get("text"):
        out.append((fact["text"][:8],))
    return out


def value_intact(fact: dict[str, Any], text: str) -> bool:
    hay = _norm(text)
    rotated = "ROTATED_TEXT" in fact.get("nuisances", [])
    for tok in fact_tokens(fact):
        if not any(_norm(t) in hay or (rotated and _norm(t)[::-1] in hay) for t in tok):
            return False
    return True


def _page_text_pdfium(pdf: Any, index: int) -> str:
    page = pdf[index]
    textpage = page.get_textpage()
    return str(textpage.get_text_range())


# ------------------------------------------------------------------ corpus build


def _select(docs: list[dict[str, Any]], seed: int) -> list[tuple[dict[str, Any], Profile]]:
    pdfs = [d for d in docs if d["format"] == "pdf"]
    realistic = [d["doc_id"] for d in pdfs if d["tier"] == "realistic"]
    picked = select_ids(seed, "v3-scan", realistic, REALISTIC_RATE)
    out = []
    for d in pdfs:
        if d["tier"] == "hard":
            out.append((d, PROFILES["heavy"]))
        elif d["doc_id"] in picked:
            out.append((d, PROFILES["light"]))
    return out


def build_scan_corpus(source: Path, out: Path, *, seed: int = 1) -> dict[str, Any]:
    np, pdfium, _, _, pil = _deps()
    del np, pil
    manifest_path = source / "manifest.json"
    if not manifest_path.is_file():
        raise ScanError(f"{source} is not a corpus v3 directory (no manifest.json)")
    src_manifest = json.loads(manifest_path.read_text("utf-8"))
    if src_manifest.get("dataset_type") != "spec_corpus_v3":
        raise ScanError("source is not a spec_corpus_v3 corpus")
    for rel, sha in src_manifest["files"].items():
        if hashlib.sha256((source / rel).read_bytes()).hexdigest() != sha:
            raise ScanError(f"source file changed since generation: {rel}")
    if out.exists():
        raise ScanError(f"{out} already exists; choose a new directory")
    docs = [
        json.loads(x) for x in (source / "truth/documents.jsonl").read_text("utf-8").splitlines()
    ]
    selected = _select(docs, seed)
    out.mkdir(parents=True)
    (out / "truth").mkdir()
    files: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    stats: dict[str, list[float]] = defaultdict(list)
    intact: dict[str, list[bool]] = defaultdict(list)
    for d, profile in selected:
        pdf = pdfium.PdfDocument(str(source / d["file"]))
        pages, words, sims = [], [], []
        lang = LANG.get(d["language"], "eng")
        ocr_text: dict[int, str] = {}
        for i in range(len(pdf)):
            page = pdf[i]
            w_pt, h_pt = float(page.get_width()), float(page.get_height())
            raw = page.render(scale=profile.dpi / 72, grayscale=True).to_pil().convert("L")
            img = degrade(raw, profile, seed=hash_seed(seed, d["doc_id"], i))
            pages.append((img, w_pt, h_pt, profile.dpi))
            wds = ocr_words(img, lang)
            words.append(wds)
            ocr_text[i + 1] = " ".join(t for t, *_ in wds)
            truth_text = _page_text_pdfium(pdf, i)
            sims.append(
                difflib.SequenceMatcher(
                    None, _norm(truth_text), _norm(ocr_text[i + 1]), autojunk=False
                ).ratio()
            )
        pdf.close()
        for variant, layer in (("IMG", None), ("OCR", words)):
            doc_id = f"{d['doc_id']}-{variant}"
            pdf_bytes = _scan_pdf(pages, layer, f"{d['title']} (scanned)")
            rel = f"docs/{d['family'].lower()}/{doc_id}.pdf"
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_bytes(pdf_bytes)
            sha = hashlib.sha256(pdf_bytes).hexdigest()
            files[rel] = sha
            nuis = ["SCAN_DEGRADATION", "NO_TEXT_LAYER" if layer is None else "OCR_TEXT_LAYER"]
            facts = []
            for f in d["facts"]:
                g = dict(f)
                g["fact_id"] = f"{doc_id}:{f['ctq_id']}"
                if layer is not None and f["status"] not in ("NOT_STATED", "PLACEHOLDER"):
                    ok = value_intact(f, " ".join(ocr_text.get(p, "") for p in f["pages"]))
                    g["ocr_value_intact"] = ok
                    intact[profile.name].append(ok)
                facts.append(g)
            rec = {
                **d,
                "doc_id": doc_id,
                "file": rel,
                "sha256": sha,
                "facts": facts,
                "source_doc_id": d["doc_id"],
                "source_sha256": d["sha256"],
                "scan_profile": profile.name,
                "scan_dpi": profile.dpi,
                "text_layer": "NONE" if layer is None else "OCR",
                "nuisances": sorted(set(d["nuisances"]) | set(nuis)),
            }
            if layer is not None:
                rec["ocr_page_similarity"] = [round(s, 4) for s in sims]
                rec["ocr_language"] = lang
            records.append(rec)
        stats[profile.name].extend(sims)
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    (out / "truth/documents.jsonl").write_text(data, "utf-8")
    files["truth/documents.jsonl"] = hashlib.sha256(data.encode("utf-8")).hexdigest()
    manifest: dict[str, Any] = {
        "dataset_type": SCAN_DATASET_TYPE,
        "corpus_version": CORPUS_VERSION,
        "seed": seed,
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
        "source_corpus": {
            "preset": src_manifest["preset"],
            "seed": src_manifest["seed"],
            "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        },
        "tools": tool_versions(),
        "selection": {
            "hard": "all PDFs (heavy profile)",
            "realistic": f"{REALISTIC_RATE:.0%} of PDFs (light profile)",
        },
        "profiles": {
            k: {"dpi": p.dpi, "max_rotation_deg": p.max_angle} for k, p in PROFILES.items()
        },
        "source_documents": len(selected),
        "documents": len(records),
        "pages": sum(len(r["ocr_page_similarity"]) for r in records if "ocr_page_similarity" in r),
        "ocr_page_similarity_mean": {k: round(sum(v) / len(v), 4) for k, v in stats.items() if v},
        "ocr_value_intact_rate": {k: round(sum(v) / len(v), 4) for k, v in intact.items() if v},
        "ocr_value_facts": {k: len(v) for k, v in intact.items()},
        "files": dict(sorted(files.items())),
        "limitations": [
            "SYNTHETIC; scan degradation and OCR errors are simulated, not measured on real scans.",
            "Byte-identical output requires the recorded tool versions.",
            "ocr_page_similarity compares normalised characters with the digital text layer.",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return manifest


def hash_seed(seed: int, doc_id: str, page: int) -> int:
    """A 31-bit seed per page (Augraphy passes it to numpy and OpenCV)."""
    return rng_for(seed, "v3-scan", doc_id, str(page)).randrange(2**31 - 1)
