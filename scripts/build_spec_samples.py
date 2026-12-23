"""Copy the SYNTHETIC sample documents of the website's SPEC review into one folder.

    python scripts/build_spec_samples.py DATA OUT [REPLIES]

DATA holds the generated corpora (``data/synthetic``; stage 26 has the commands). OUT gets the
files, the register, ``samples.json`` with their hashes and ``ai_replies/``; it is git-ignored
under ``data/processed/`` and goes into the service image at build time. REPLIES holds the paid
replies of the blind test CA-083 (default ``data/processed/spec-llm/replies``). With them the
AI version shows what the model really answered, without a new call.

Two groups. ``standard`` has two documents per material and is offered in both versions, so that
they can be compared: one the rules can read and one in a layout they cannot read, which has a
stored AI reply. ``basic`` has one short document per material, in the rules version only. The
reasons for the choice are in stage 29, section 9.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

SMALL, STANDARD = "small", "standard"
BLIND_1, BLIND_2 = "standard-holdout7-s8501", "standard-holdout7-s8502"
SAMPLES = {  # id: (group, corpus, document)
    "frame-quality-spec": ("basic", SMALL, "V3-AF-QS-03-S03"),  # everything passes
    "junction-box-data-sheet": ("basic", SMALL, "V3-JB-DS-03-S03"),  # one value outside the limit
    "encapsulant-certificate": ("basic", SMALL, "V3-EN-COA-02-S02"),  # Excel certificate
    "glass-quality-spec": ("basic", SMALL, "V3-GL-QS-03-S03"),  # one statement to judge
    "cell-catalogue": ("basic", SMALL, "V3-CE-CAT-02-S02"),  # ten pages, several products
    "glass-catalogue-9p": ("standard", STANDARD, "V3-GL-CAT-05-S05"),
    "glass-catalogue-6p": ("standard", BLIND_2, "V3-GL-CAT-03-S03"),
    "encapsulant-catalogue-22p": ("standard", STANDARD, "V3-EN-CAT-13-S01"),
    "encapsulant-certificate-1p": ("standard", BLIND_1, "V3-EN-COA-03-S03"),
    "frame-catalogue-13p": ("standard", STANDARD, "V3-AF-CAT-03-S03"),
    "frame-quality-spec-2p": ("standard", BLIND_2, "V3-AF-QS-09-S03"),
    "cell-quality-spec-11p": ("standard", STANDARD, "V3-CE-QS-09-S03"),
    "cell-quality-spec-6p": ("standard", BLIND_2, "V3-CE-QS-11-S05"),
    "junction-box-catalogue-10p": ("standard", STANDARD, "V3-JB-CAT-03-S03"),
    "junction-box-catalogue-6p": ("standard", BLIND_2, "V3-JB-CAT-11-S05"),
}
# Reply for each document the rules cannot read; the key covers document, prompt, schema and model.
REPLY_KEYS = {
    "glass-catalogue-6p": "8466463f46bd1b0c0f37523f2bfc5e2ea1b0ca4407a4210791a0b48eca11940c",
    "encapsulant-certificate-1p": (
        "c77bdeafcb24d257163cd9e5e9733ce3add94d8fea0a8fb68e688d2b3b7aaf6e"
    ),
    "frame-quality-spec-2p": "12cb0245df3afd2df7e3bf7fde0ee57ba0123c2aa523570053c484b73d986e6c",
    "cell-quality-spec-6p": "3a958310abc327b2c074ba7bbed6cec1d7a70d1baf5d66d81df93df1a3f87fc4",
    "junction-box-catalogue-6p": (
        "f2c22fe3b4ab822d8b377a20530ddba5279d4a428f47c6556f888fb6f0bb5f04"
    ),
}


def main() -> int:
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    replies = Path(sys.argv[3]) if len(sys.argv) > 3 else data.parent / "processed/spec-llm/replies"
    if (out / "samples.json").is_file():  # samples of an earlier list
        for old in json.loads((out / "samples.json").read_text("utf-8"))["samples"]:
            (out / old["file"]).unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ai_replies").mkdir(exist_ok=True)
    records: dict[str, dict[str, dict]] = {}
    seeds: dict[str, int] = {}
    registers: dict[bytes, Path] = {}
    samples, skipped = [], []
    for sample_id, (group, name, doc_id) in SAMPLES.items():
        corpus = data / f"spec-corpus-v3-{name}-3.2.0"
        reply = replies / f"{REPLY_KEYS[sample_id]}.json" if sample_id in REPLY_KEYS else None
        if not corpus.is_dir() or (reply and not reply.is_file()):
            skipped.append(sample_id)
            continue
        if name not in records:
            manifest = json.loads((corpus / "manifest.json").read_text("utf-8"))
            if manifest["evidence_class"] != "SYNTHETIC":
                raise SystemExit("only a SYNTHETIC corpus may be shown on the website")
            seeds[name] = manifest["seed"]
            lines = (corpus / "truth/documents.jsonl").read_text("utf-8").splitlines()
            records[name] = {r["doc_id"]: r for r in map(json.loads, lines)}
            register = corpus / "truth/ctq_register.json"
            registers[register.read_bytes()] = register
        rec = records[name][doc_id]
        ((family, variant),) = rec["target_variants"].items()
        source = corpus / rec["file"]
        file = f"{sample_id}{source.suffix}"
        shutil.copyfile(source, out / file)
        if reply:
            shutil.copyfile(reply, out / "ai_replies" / reply.name)
        choice = {"family": family, "variant": variant, "genre": rec["genre"]}
        samples.append(
            {
                "id": sample_id,
                "group": group,
                "file": file,
                "source": f"{name}/{doc_id}",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "choice": choice | {"product": rec["target_product"], "lot": None},
            }
        )
    if len(registers) != 1:
        raise SystemExit(f"the corpora need one and the same register, found {len(registers)}")
    shutil.copyfile(next(iter(registers.values())), out / "ctq_register.json")
    info = {"evidence_class": "SYNTHETIC", "corpus_seeds": seeds, "samples": samples}
    (out / "samples.json").write_text(json.dumps(info, indent=1) + "\n", "utf-8")
    print(f"{len(samples)} samples written to {out}")
    if skipped:
        print("left out, corpus or stored AI reply not found:", ", ".join(skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
