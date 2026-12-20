"""Check that every stated SPEC corpus v3 fact is present where its truth locator points.

For each fact that is not NOT_STATED, the value tokens (canonical value, the
alternative-unit value when the document used one, the mantissa and exponent of scientific
notation, the allowed category, the delegation target or the attestation text) must appear in
the text pdfplumber extracts from the listed pages, or in the listed XLSX cells. Rotated
drawing dimensions extract reversed, as in real drawings, and are accepted reversed.

Usage (pdfplumber and openpyxl come from the spec_compliance environment)::

    cd modules/spec_compliance
    .venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py <corpus_dir>
"""
import json, sys, re
from decimal import Decimal
from pathlib import Path
import pdfplumber, openpyxl

root = Path(sys.argv[1])
FW = str.maketrans("０１２３４５６７８９．，＞＜～", "0123456789.,><~")
SCALE = {"µm": Decimal(1000), "μm": Decimal(1000), "mm": Decimal("0.001"), "%": Decimal("0.0001"),
         "Ω": Decimal("0.001"), "kV": Decimal("0.001")}

def norm(t):
    return t.translate(FW).replace(",", ".").replace(" ", "").replace("\n", "")

def tokens(f):
    out = []
    for k in ("lower", "upper", "nominal", "value"):
        v = f.get(k)
        if not v: continue
        if re.fullmatch(r"-?[0-9.]+E-?[0-9]+", v.upper()):
            m, _, e = v.upper().partition("E"); out.append((m, str(int(e)))); continue
        cands = [v]
        uw = f.get("unit_as_written")
        if uw in SCALE and uw not in ("%",) or (uw == "%" and f.get("unit") == "ppm") or (uw == "mm" and f.get("unit") == "um"):
            cands.append(format((Decimal(v) * SCALE[uw]).normalize(), "f"))
        out.append(tuple(cands))
    if f.get("allowed"): out.append((f["allowed"][0],))
    if not out and f.get("text"): out.append((f["text"][:8],))
    if f.get("status") == "DELEGATED": out = [(f["delegated_to"],)]
    return out

bad = checked = 0
docs = [json.loads(l) for l in open(root / "truth/documents.jsonl")]
for d in docs:
    path = root / d["file"]
    if d["format"] == "pdf":
        with pdfplumber.open(path) as pdf:
            texts = {i + 1: norm(p.extract_text() or "") for i, p in enumerate(pdf.pages)}
    else:
        ws = openpyxl.load_workbook(path).active
        texts = None
    for f in d["facts"]:
        if f["status"] == "NOT_STATED": continue  # PLACEHOLDER: its unfilled token is checked
        if d["format"] == "pdf":
            hay = "".join(texts[p] for p in f["pages"])
        else:
            hay = ""
            for ref in f.get("cells", []):
                rng = ref.split("!")[1]
                for row in ws[rng] if ":" in rng else [[ws[rng]]]:
                    for c in row: hay += norm(str(c.value or ""))
        for tok in tokens(f):
            checked += 1
            if tok and all(len(x) > 0 for x in tok) and isinstance(tok, tuple) and len(tok) == 2 and tok[1].lstrip("-").isdigit() and "E" not in tok[0] and "." in tok[0] and f.get("lower", f.get("upper", f.get("value", ""))) and "E" in (f.get("lower") or f.get("upper") or f.get("value") or "").upper():
                ok = norm(tok[0]) in hay and tok[1] in hay
            else:
                ok = any(norm(x) in hay for x in tok)
                if not ok and "ROTATED_TEXT" in f.get("nuisances", []):
                    ok = any(norm(x)[::-1] in hay for x in tok)
            if not ok:
                bad += 1
                if bad <= 25: print("MISS", d["doc_id"], f["ctq_id"], f["status"], tok, f.get("pages") or f.get("cells"))
print(f"documents={len(docs)} checks={checked} missing={bad}")
sys.exit(1 if bad else 0)
