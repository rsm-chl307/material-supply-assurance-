"""Copy the SYNTHETIC sample documents of the website's SPEC review into one folder.

    python scripts/build_spec_samples.py DATA OUT [REPLIES]

DATA holds the generated corpora (``data/synthetic``; stage 26 has the commands). OUT gets the
files, the register, ``samples.json`` with their hashes and ``ai_replies/``; it is git-ignored
under ``data/processed/`` and goes into the service image at build time. REPLIES holds the paid
replies (CA-090; default ``data/processed/spec-llm/replies``). With them the
AI version shows what the model really answered, without a new call.

Two groups with one document per material. ``standard`` is offered in both versions, so that they
can be compared: the rules read the table, about half of the items, and a stored AI reply covers
the rest. ``basic`` is short and readable by the rules; it is in the rules version only. The
reasons for the choice are in stage 29, section 9.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

SMALL = "small"
DEMO = "demo-s9001"
SAMPLES = {  # id: (group, corpus, document)
    "frame-quality-spec": ("basic", SMALL, "V3-AF-QS-03-S03"),  # everything passes
    "junction-box-data-sheet": ("basic", SMALL, "V3-JB-DS-03-S03"),  # one value outside the limit
    "encapsulant-certificate": ("basic", SMALL, "V3-EN-COA-02-S02"),  # Excel certificate
    "glass-quality-spec": ("basic", SMALL, "V3-GL-QS-03-S03"),  # one statement to judge
    "cell-catalogue": ("basic", SMALL, "V3-CE-CAT-02-S02"),  # ten pages, several products
    "glass-standard": ("standard", DEMO, "V3-GL-CAT-03-S03"),
    "encapsulant-standard": ("standard", DEMO, "V3-EN-CAT-04-S04"),
    "frame-standard": ("standard", DEMO, "V3-AF-CAT-03-S03"),
    "cell-standard": ("standard", DEMO, "V3-CE-CAT-13-S01"),
    "junction-box-standard": ("standard", DEMO, "V3-JB-CAT-10-S04"),
}
# Reply for the items the rules leave open; the key covers document, prompt, schema and model.
REPLY_KEYS = {
    "glass-standard": "ebc0e184b2dc33b50dd3ab0e51a1b9b74b07692b79e4764ddd8a9b4140141819",
    "encapsulant-standard": "fa030265042aca9c0e615c55303c62475974996dceaa38630de88188cf8f1e5b",
    "frame-standard": "4fdb080dcd3dcde1faf65e989f9845d4d15f6d31a2c80205f4f8071418596093",
    "cell-standard": "157c95e78fa8fa9fc8dff4565e149f7becb7f8f8f6cddca14fc2bc0127d837ad",
    "junction-box-standard": "c94e5635bc9e4b6b19bf482a5231f370528cb8093cbcf89b5e344fcea32ec283",
}


def main() -> int:
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    replies = Path(sys.argv[3]) if len(sys.argv) > 3 else data.parent / "processed/spec-llm/replies"
    if (out / "samples.json").is_file():  # samples of an earlier list
        for old in json.loads((out / "samples.json").read_text("utf-8"))["samples"]:
            (out / old["file"]).unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ai_replies").mkdir(exist_ok=True)
    for old_reply in (out / "ai_replies").glob("*.json"):  # copies; the originals are in REPLIES
        old_reply.unlink()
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
