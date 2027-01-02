"""Score the Copilot and the case agent on sealed questions (docs/planning/ASSISTANT_TRIAL_PLAN.md).

Run in apps/backend: uv run python ../../scripts/score_assistant.py SET OUT [--ai] [--try]
Without --ai the keyword rules and the fixed order are scored and nothing is paid. --try asks five
questions of the developer instead of the set, to see the connection and the cost.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from msa_backend.followup.app import create_app
from msa_backend.followup.assistant_ai import from_environment

ROOT = Path(__file__).resolve().parents[1]
BASE = "/api/followup"
TRY = [
    "哪些料快不夠了",
    "RM-1316 怎麼辦",
    "幫我跟供應商講一聲",
    "SO-00093 趕得上嗎",
    "今天午餐吃什麼",
]

parser = argparse.ArgumentParser()
parser.add_argument("set", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--ai", action="store_true")
parser.add_argument("--part", choices=("questions", "cases", "all"), default="all")
parser.add_argument("--try", dest="only_try", action="store_true")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)

mail = ROOT / "data/synthetic/mail-demo"
register = ROOT / "data/processed/spec-web/samples/ctq_register.json"
folder = Path(tempfile.mkdtemp())
app = create_app(
    folder,
    demo=ROOT / "data/synthetic/followup-month",
    mart=os.environ["MSA_ERP_DEMO_MART_URL"],
    mail=mail,
    register=register,
)
client = TestClient(app, headers={"X-Followup": "1"})
client.post(f"{BASE}/demo").raise_for_status()
client.get(f"{BASE}/mail").raise_for_status()
if args.ai:
    app.state.assistant_ai = from_environment(os.environ, args.out)
    if app.state.assistant_ai is None or not app.state.assistant_ai.available():
        raise SystemExit("no model: MSA_FOLLOWUP_AI, the key or the kill switch")
    app.state.case_ai = app.state.assistant_ai


def ask(question: str, material: str | None) -> dict:
    started = time.monotonic()
    answer = client.post(
        f"{BASE}/assistant/ask", json={"question": question, "material_id": material}
    )
    answer.raise_for_status()
    return {**answer.json(), "seconds": round(time.monotonic() - started, 1)}


if args.only_try:
    for question in TRY:
        got = ask(question, None)
        print(question, got["read_by"], got["query"], got["topic"], got["screen"], got["seconds"])
    raise SystemExit

# 1. Questions.
rows = []
questions = json.loads((args.set / "questions.json").read_text("utf-8"))
for q in questions if args.part != "cases" else []:
    got = ask(q["question"], q["open_material"])
    right = got["query"] == q["query"]
    if right and q["topic"]:
        right = got["topic"] == q["topic"]
    if right and q["query"] == "OPEN_SCREEN" and q["screen"]:
        right = (got["screen"] or {}).get("page") == q["screen"]
    chosen_by_person = False
    if right and q["query"] == "MATERIAL" and q["open_material"] and not q["name"]:
        right = (got["screen"] or {}).get("material") == q["open_material"]
    elif right and q["name"] and q["query"] in ("MATERIAL", "SUPPLIER", "ORDER"):
        shown = json.dumps(got["findings"], ensure_ascii=False) + json.dumps(got["screen"])
        offered = json.dumps(got["candidates"], ensure_ascii=False)
        right = any(name in shown for name in q["name"])
        chosen_by_person = not right and any(name in offered for name in q["name"])
    rows.append({**q, "got": got, "right": right, "offered": chosen_by_person})
for group in ("in_scope", "change", "outside"):
    of = [r for r in rows if r["group"] == group]
    print(
        group,
        len(of),
        "right",
        sum(r["right"] for r in of),
        "person chooses",
        sum(r["offered"] for r in of),
        "other",
        sum(not r["right"] and not r["offered"] for r in of),
    )
wrong = Counter((r["query"], r["got"]["query"]) for r in rows if not r["right"])
print("not right (expected, got):", dict(wrong))
print("read by:", dict(Counter(r["got"]["read_by"] for r in rows)))

# 2. Cases, morning by morning.
cases = []
sealed = json.loads((args.set / "cases.json").read_text("utf-8"))
for c in sorted(sealed, key=lambda c: c["day"]) if args.part != "questions" else []:
    body = {"material_id": c["material_id"], "day": c["day"]}
    answer = client.post(f"{BASE}/assistant/case", json=body)
    answer.raise_for_status()
    got = answer.json()
    if got["as_of"] != c["day"]:
        raise SystemExit("the case was prepared for another day")
    looks = {look.split(" ")[0] for look in got["looks"]}
    missing = sorted(set(c["needed"]) - looks)
    cases.append({**c, "got": got, "missing": missing, "extra": sorted(looks - set(c["needed"]))})
print("cases", len(cases), "complete", sum(not c["missing"] for c in cases))
print("missing:", dict(Counter(m for c in cases for m in c["missing"])))
print("not needed:", dict(Counter(m for c in cases for m in c["extra"])))
print(
    "looks:",
    sum(len(c["got"]["looks"]) for c in cases),
    "by",
    dict(Counter(c["got"]["chosen_by"] for c in cases)),
)
name = "ai" if args.ai else "rules"
(args.out / f"{name}-{args.part}.json").write_text(
    json.dumps({"questions": rows, "cases": cases}, ensure_ascii=False, indent=1), "utf-8"
)
