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
    "cell-standard": ("standard", DEMO, "V3-CE-CAT-10-S04"),
    "junction-box-standard": ("standard", DEMO, "V3-JB-CAT-10-S04"),
}
# Replies: first design (items the rules leave open), second design (every item, CA-149, made by
# spec_sample_replies.py). The key covers document, prompt, schema and model.
REPLY_KEYS = {
    "glass-standard": (
        "d12a251478f65e93b74beb47c21a7a36ee6846d98ebea5ef5b7810517399e71a",
        "1c642ef93e1dd7eb19649217b8ca4c8366c92c8d10aaeb9d6332e33583d3356f",
    ),
    "encapsulant-standard": (
        "eaa729ce09c0b18dd40bb2eaabd9684f60bdf9566a16aba4a40f64d93f7f96c8",
        "c1475fe9ce6f4bf72fbb11861b99adebf2797e460d095350f8a18971242cc02a",
    ),
    "frame-standard": (
        "8decdfe5d8be978aeb837e218e04df3ef1ecc78bb6d9cc0d50cba908724318aa",
        "452d570d8839608d680c19e1cc0987f7da265cd41e72a341f3918973040f6341",
    ),
    "cell-standard": (
        "fb55d5e72cd24dc24e51b820744031ce156b7fd8c6b83fc928695cc34b2bcd62",
        "eafbb898fe782d9df1bf104b0db87714e5e0912ad157429f87fea8705c1f45cf",
    ),
    "junction-box-standard": (
        "c6d60dfcab54b9f0b93fc21f8898fdd0d95c9eb3ec371da36378184cacd078e6",
        "1151cfab5a8dcd9161f450fe0631243befe932a10a48f2babc593feaa3f6c294",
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
    for old_reply in (out / "ai_replies").glob("*.json"):  # copies; the originals are in REPLIES
        old_reply.unlink()
    records: dict[str, dict[str, dict]] = {}
    seeds: dict[str, int] = {}
    registers: dict[bytes, Path] = {}
    samples, skipped = [], []
    for sample_id, (group, name, doc_id) in SAMPLES.items():
        corpus = data / f"spec-corpus-v3-{name}-3.2.0"
        stored = [replies / f"{key}.json" for key in REPLY_KEYS.get(sample_id, ())]
        if not corpus.is_dir() or not all(reply.is_file() for reply in stored):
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
        for reply in stored:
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
