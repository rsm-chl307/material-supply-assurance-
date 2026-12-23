"""Trial read of one untrusted file in its own process, with memory and CPU limits.

    python -m msa_backend.spec_probe FILE REGISTER MAX_PAGES

A damaged or hostile file can keep a document parser busy for a very long time or fill the
memory. Here that ends this process only, not the service. Exit status: 0 readable,
2 too many pages, anything else not readable.
"""

from __future__ import annotations

import resource
import sys
from pathlib import Path

MEMORY = 1_500 * 1024 * 1024
CPU_SECONDS = 60


def main() -> int:
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
    import pdfplumber
    from spec_compliance.v3.material import detect_material
    from spec_compliance.v3.reader import read_document
    from spec_compliance.v3.register import load_register

    path, register, max_pages = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
    if path.suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > max_pages:
                return 2
    doc = read_document(path)
    detect_material(doc, load_register(register))
    return 3 if doc.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
