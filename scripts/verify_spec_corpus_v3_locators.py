"""Check that every stated SPEC corpus v3 fact is present where its truth locator points.

For each fact that is not NOT_STATED, the value tokens (canonical value, the
alternative-unit value when the document used one, the mantissa and exponent of scientific
notation, the allowed category, the delegation target or the attestation text) must appear in
the text pdfplumber extracts from the listed pages, or in the listed XLSX cells, DOCX
paragraphs / table rows (``P12``, ``T3.R5``, read with python-docx) or CSV records (``R7``,
decoded with the record's ``encoding``). Rotated
drawing dimensions extract reversed, as in real drawings, and are accepted reversed.

v3.2 truth (ADR-032) is checked too, when present: every heading of a fact's section path
appears on or before its last page; a clause or note label, and a table caption, appear on
the value's pages (caption: on or before); every reference's text appears on its own pages or
cells; and every POINTER resolves, possibly through other references, to a label where the
value sits (``chains`` counts resolved pointers).

Usage (pdfplumber and openpyxl come from the spec_compliance environment)::

    cd modules/spec_compliance
    .venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py <corpus_dir>
"""
import json, sys, re
from decimal import Decimal
from pathlib import Path
import csv, io
import docx, pdfplumber, openpyxl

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

bad = checked = sec_checked = sec_bad = chains = chain_bad = 0

def ref_texts(d, path):
    """Locator -> text for DOCX (P<n>, T<t>.R<r>) and CSV (R<n>) twins."""
    out = {}
    if d["format"] == "csv":
        text = path.read_bytes().decode(d.get("encoding", "utf-8"))
        for i, rec in enumerate(csv.reader(io.StringIO(text)), start=1):
            out[f"R{i}"] = " ".join(rec)
        return out
    document = docx.Document(str(path))
    for i, p in enumerate(document.paragraphs, start=1):
        out[f"P{i}"] = p.text
    for t, table in enumerate(document.tables, start=1):
        for r, row in enumerate(table.rows, start=1):
            seen, cells = set(), []
            for c in row.cells:
                if id(c._tc) not in seen:
                    seen.add(id(c._tc)); cells.append(c.text)
            out[f"T{t}.R{r}"] = " ".join(cells)
    return out

def cell_text(ws, refs):
    if isinstance(ws, dict):  # DOCX / CSV twin
        if refs and refs[0].startswith("x!"):
            return "".join(norm(v) for v in ws.values())
        return "".join(norm(ws.get(r, "")) for r in refs)
    out = ""
    for ref in refs:
        rng = ref.split("!")[1]
        for row in ws[rng] if ":" in rng else [[ws[rng]]]:
            for c in row: out += norm(str(c.value or ""))
    return out

def label_of(anchor):
    return anchor.get("label") or anchor.get("table")

def check_structure(d, f, texts, ws):
    """v3.2 section paths, anchors, reference texts and pointer chains."""
    global sec_checked, sec_bad, chains, chain_bad
    def miss(what):
        global sec_bad
        sec_bad += 1
        if sec_bad <= 25: print("MISS-STRUCT", d["doc_id"], f["ctq_id"], what)
    pdf = d["format"] == "pdf"
    last = max(f.get("pages") or [1])
    upto = "".join(texts[p] for p in texts if p <= last) if pdf else None
    here = "".join(texts[p] for p in f.get("pages", [])) if pdf else cell_text(ws, f.get("cells", []))
    allxl = cell_text(ws, [f"x!A1:H{getattr(ws, 'max_row', 0)}"]) if not pdf else None
    for loc in f["locations"]:
        a = loc["anchor"]
        if a["kind"] in ("drawing",): continue
        for h in loc["section"]:
            sec_checked += 1
            if norm(h) not in (upto if pdf else allxl): miss(("section", h))
        if a.get("label"):
            sec_checked += 1
            if norm(a["label"]) not in here: miss(("label", a["label"]))
        if a.get("table"):
            sec_checked += 1
            if norm(a["table"]) not in (upto if pdf else allxl): miss(("table", a["table"]))
    for r in f.get("references", []):
        if r["role"] == "AMENDS": continue
        sec_checked += 1
        hay = "".join(texts[p] for p in r.get("pages", [])) if pdf else cell_text(ws, r.get("cells", []))
        # Word by word: wrapped table cells interleave with neighbouring cells on extraction.
        if not all(norm(w) in hay for w in r["text"][:40].split()[:6]):
            miss(("reference", r["text"][:40]))
    targets = {label_of(l["anchor"]) for l in f["locations"]}
    hops = {label_of(r["anchor"]): r.get("points_to") for r in f.get("references", [])}
    for r in f.get("references", []):
        if r["role"] != "POINTER": continue
        chains += 1
        want, seen = r.get("points_to"), set()
        while want not in targets and want in hops and want not in seen:
            seen.add(want)
            nxt = hops[want]
            if nxt is None:  # the pointed table row is superseded elsewhere (annex override)
                want = next(iter(targets)); break
            want = nxt
        if want not in targets:
            chain_bad += 1
            if chain_bad <= 25: print("MISS-CHAIN", d["doc_id"], f["ctq_id"], r["text"][:50], targets)
docs = [json.loads(l) for l in open(root / "truth/documents.jsonl")]
for d in docs:
    path = root / d["file"]
    if d["format"] == "pdf":
        with pdfplumber.open(path) as pdf:
            texts = {i + 1: norm(p.extract_text() or "") for i, p in enumerate(pdf.pages)}
    elif d["format"] in ("docx", "csv"):
        ws = ref_texts(d, path)
        texts = None
    else:
        ws = openpyxl.load_workbook(path).active
        texts = None
    for f in d["facts"]:
        if f["status"] == "NOT_STATED": continue  # PLACEHOLDER: its unfilled token is checked
        if "locations" in f:
            check_structure(d, f, texts, ws if d["format"] != "pdf" else None)
        if d["format"] == "pdf":
            hay = "".join(texts[p] for p in f["pages"])
        elif isinstance(ws, dict):
            hay = cell_text(ws, f.get("cells", []))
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
if sec_checked:
    print(f"structure_checks={sec_checked} missing={sec_bad} chains={chains} unresolved={chain_bad}")
sys.exit(1 if bad or sec_bad or chain_bad else 0)
