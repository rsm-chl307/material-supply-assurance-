"""Optional cache of parsed documents for repeated development scoring.

Reading PDFs takes most of a scoring run, and rule changes do not alter the files. The cache is
off unless ``MSA_SPEC_READ_CACHE`` names a local directory. A key covers the file content, the
reader source and the PDF library versions, so a change to any of them reads the file again.
Only the benchmarks use it: product code and final holdout runs always read the file itself.
The entries are pickles written by this code; never point the variable at a foreign directory.
"""

from __future__ import annotations

import hashlib
import os
import pickle
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from spec_compliance.v3 import reader
from spec_compliance.v3.reader import Document, read_document

ENV = "MSA_SPEC_READ_CACHE"


@lru_cache(maxsize=1)
def _reader_key() -> bytes:
    parts = [Path(reader.__file__).read_bytes()]
    parts += [
        version(p).encode() for p in ("pdfplumber", "pdfminer.six", "openpyxl", "python-docx")
    ]
    return hashlib.sha256(b"\0".join(parts)).digest()


def read_for_benchmark(path: Path) -> Document:
    root = os.environ.get(ENV)
    if not root:
        return read_document(path)
    key = hashlib.sha256(_reader_key() + path.suffix.encode() + path.read_bytes()).hexdigest()
    entry = Path(root) / key[:2] / f"{key}.pickle"
    if entry.exists():
        doc: Document = pickle.loads(entry.read_bytes())
        doc.path = str(path)
        return doc
    doc = read_document(path)
    entry.parent.mkdir(parents=True, exist_ok=True)
    tmp = entry.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(pickle.dumps(doc))
    tmp.replace(entry)  # atomic: parallel workers never see half a file
    return doc
