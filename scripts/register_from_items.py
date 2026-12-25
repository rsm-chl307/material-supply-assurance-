"""Build the register of a labelled test set from its item list, as the website would.

    cd apps/backend
    uv run --no-sync python ../../scripts/register_from_items.py ITEMS_JSON REGISTER_JSON

Uses the code of the setup page (``msa_backend.spec_setup.draft_payload``) as if an administrator
had typed the items, names and limits. It reads the item list only, never a document, so the
register cannot be fitted to the test set. Two things differ from the website: the ids are those
of the labels, and the trial mode is off, because it would hide a wrong decision.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from msa_backend.spec_setup import draft_payload


def item(i: dict[str, Any]) -> dict[str, Any]:
    names = [n for lang in ("en", "zh") for n in i["aliases"][lang]]
    return {
        "name_en": i["name"],
        "name_zh": i["name_zh"],
        "shape": i["requirement_type"],
        "unit": i["unit"] or "1",
        "names": [{"text": n, "typed": True, "answer": "YES"} for n in names],
        "limits": i["requirement"],
        "limit_confirmed": True,
    }


def main() -> int:
    source, target = map(Path, sys.argv[1:])
    raw = source.read_bytes()
    families = {}
    for code, m in json.loads(raw)["materials"].items():
        draft = {"name_en": m["label"], "name_zh": m["label_zh"], "items": [*map(item, m["items"])]}
        _, payload = draft_payload(draft, set())
        for ctq, i in zip(payload["ctqs"], m["items"], strict=True):
            ctq["ctq_id"] = i["item_id"]
        prefix = m["items"][0]["item_id"].split(".")[0]
        families[code] = payload | {"prefix": prefix, "variants": m["variants"], "trial": False}
    out = {
        "register_version": f"testset-{hashlib.sha256(raw).hexdigest()[:8]}",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "evidence_class": "SYNTHETIC",
        "note": "Fictional buyer requirements for a test set. Not purchasing limits.",
        "families": families,
    }
    if target.exists():
        raise SystemExit("the register exists already")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(len(families), "materials,", sum(len(f["ctqs"]) for f in families.values()), "items")
    print("sha256", hashlib.sha256(target.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
