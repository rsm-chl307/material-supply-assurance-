"""Which material, product and kind of document a mail is about. Words only, no AI."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from followup_contracts import Part

# The first line that fits counts: a certificate often says "specification" too.
GENRES = (
    (
        "COA_OR_CERT",
        r"certificate|\bcoa\b|test report|檢驗報告|检验报告|出貨檢驗|出货检验|分析證明|成績書",
    ),
    ("SUPPLIER_CATALOGUE", r"catalogue|catalog|型錄|型录|目錄"),
    (
        "SUPPLIER_QUALITY_SPEC",
        r"quality specification|quality spec|品質規格|质量规格|承認書|承认书|品質標準",
    ),
    ("SUPPLIER_DATASHEET", r"data\s?sheet|technical specification|specification|規格|规格|資料表"),
)
PRODUCT = re.compile(r"(?<![A-Za-z0-9-])[A-Z]{2,5}-\d{2,6}[A-Z0-9]{0,6}(?![A-Za-z0-9-])")


def genre_of(filename: str, first_rows: Sequence[str]) -> str | None:
    """The kind of document, from its title and file name; None: nothing says it."""
    for text in (" ".join(first_rows[:3]), filename.replace("-", " ").replace("_", " ")):
        for genre, words in GENRES:
            if re.search(words, text, re.IGNORECASE):
                return genre
    return None


def materials_named(text: str, parts: Iterable[Part]) -> list[str]:
    """Materials named by number, else by name; a long name wins over a shorter one inside it."""
    parts = list(parts)
    upper = text.upper()
    by_number = []
    for part in parts:
        number = re.escape(part.material_id.upper())
        if re.search(rf"(?<![A-Z0-9-]){number}(?![A-Z0-9])", upper):
            by_number.append(part.material_id)
    if by_number:
        return by_number

    found = []
    rest = re.sub(r"\s+", "", text).upper()
    for part in sorted(parts, key=lambda p: -len(p.name)):
        name = re.sub(r"\s+", "", part.name).upper()
        if len(name) >= 3 and name in rest:
            found.append(part.material_id)
            rest = rest.replace(name, "\n")
    return found


def products_named(
    mail_text: str, filename: str, rows: Sequence[str], own_numbers: Iterable[str]
) -> list[str]:
    """Product codes of the supplier that may be meant. One: it is clear. Several: ask a person."""
    own = {n.upper() for n in own_numbers}
    document = "\n".join(rows)
    in_document = [p for p in dict.fromkeys(PRODUCT.findall(document)) if p not in own]

    named = PRODUCT.findall(mail_text) + PRODUCT.findall(filename.upper())
    both = [p for p in dict.fromkeys(named) if p in in_document]
    if both:
        return both

    # "Product AFP-31135" near the top of the document.
    for row in rows[:12]:
        if re.search(r"product|type|model|型號|型号|品名|產品|产品", row, re.IGNORECASE):
            titled = [p for p in PRODUCT.findall(row) if p in in_document]
            if len(titled) == 1:
                return titled
    return in_document
