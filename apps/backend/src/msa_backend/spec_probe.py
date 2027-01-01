"""Trial read of one untrusted file in its own process, with memory and CPU limits.

    python -m msa_backend.spec_probe FILE REGISTER MAX_PAGES

A damaged or hostile file can keep a document parser busy for a very long time or fill the
memory. Here that ends this process only, not the service. Exit status: 0 readable,
2 too many pages, anything else not readable.
"""

from __future__ import annotations

import os
import resource
import subprocess
import sys
import threading
from pathlib import Path

from msa_backend.spec_cases import StoreError

MEMORY = 900 * 1024 * 1024  # normal files need under 500; the service has 2 GB in all
CPU_SECONDS = 60
_READING = threading.BoundedSemaphore(1)  # one untrusted file at a time


def read_safely(path: Path, register: Path, max_pages: int, timeout_s: float) -> None:
    """The trial read, started by a service. Raises when the file must not be read."""
    if not _READING.acquire(timeout=20):
        raise StoreError(503, "busy", "Other files are being read; try again shortly")
    try:
        args = [str(path), str(register), str(max_pages)]
        done = subprocess.run(
            [sys.executable, "-m", "msa_backend.spec_probe", *args],
            timeout=timeout_s,
            capture_output=True,
            check=False,
            env={"PATH": os.environ.get("PATH", ""), "OPENBLAS_NUM_THREADS": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        raise StoreError(422, "too_complex", "Reading this file takes too long") from exc
    finally:
        _READING.release()
    if done.returncode == 2:
        raise StoreError(413, "too_many_pages", f"The PDF has more than {max_pages} pages")
    if done.returncode != 0:
        raise StoreError(422, "unreadable_file", "The file cannot be read")


def main() -> int:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"  # each thread would reserve memory of its own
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
