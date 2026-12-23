"""Copy the SYNTHETIC sample documents of the website's SPEC review into one folder.

    python scripts/build_spec_samples.py CORPUS OUT

CORPUS is the ``small`` v3.2 corpus (stage 26). OUT gets the files, the register and
``samples.json`` with their hashes; it is git-ignored under ``data/processed/`` and goes into the
service image at build time. One document per material, chosen so that a visitor sees every kind
of result.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

SAMPLES = {
    "frame-quality-spec": "V3-AF-QS-03-S03",  # everything passes
    "junction-box-data-sheet": "V3-JB-DS-03-S03",  # one value outside the limit
    "encapsulant-certificate": "V3-EN-COA-02-S02",  # Excel certificate
    "glass-quality-spec": "V3-GL-QS-03-S03",  # one statement for a person to judge
    "cell-catalogue": "V3-CE-CAT-02-S02",  # ten pages, several products
}


def main() -> int:
    corpus, out = Path(sys.argv[1]), Path(sys.argv[2])
    manifest = json.loads((corpus / "manifest.json").read_text("utf-8"))
    if manifest["evidence_class"] != "SYNTHETIC":
        raise SystemExit("only a SYNTHETIC corpus may be shown on the website")
    lines = (corpus / "truth/documents.jsonl").read_text("utf-8").splitlines()
    records = {r["doc_id"]: r for r in map(json.loads, lines)}
    out.mkdir(parents=True, exist_ok=True)
    samples = []
    for sample_id, doc_id in SAMPLES.items():
        rec = records[doc_id]
        ((family, variant),) = rec["target_variants"].items()
        source = corpus / rec["file"]
        name = f"{sample_id}{source.suffix}"
        shutil.copyfile(source, out / name)
        choice = {"family": family, "variant": variant, "genre": rec["genre"]}
        samples.append(
            {
                "id": sample_id,
                "file": name,
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "choice": choice | {"product": rec["target_product"], "lot": None},
            }
        )
    shutil.copyfile(corpus / "truth/ctq_register.json", out / "ctq_register.json")
    info = {"evidence_class": "SYNTHETIC", "corpus_seed": manifest["seed"], "samples": samples}
    (out / "samples.json").write_text(json.dumps(info, indent=1) + "\n", "utf-8")
    print(f"{len(samples)} samples written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
