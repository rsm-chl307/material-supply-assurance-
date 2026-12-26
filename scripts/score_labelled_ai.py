"""Score the AI-assisted version of the SPEC review on the locked, labelled documents.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/score_labelled_ai.py FOLDER --out DIR   # free estimate
    uv run --no-sync python ../../scripts/score_labelled_ai.py FOLDER --out DIR --approved-cap-usd N
    uv run --no-sync python ../../scripts/score_labelled_ai.py FOLDER --out DIR --stored   # free

The paid run needs the Owner's approval, OPENAI_API_KEY and MSA_LLM_KILL_SWITCH=0 for this one
command, and is refused if DIR already holds a result. Replies are stored in DIR.

The rule is fixed before the run: ``spec_compliance.llm_fallback.worth`` (ADR-050). CA-116 used
the older rule, which is measures 1b and 2 of it. Reported besides: what would happen if a person
accepted every suggestion unread.

Since CA-117 a value whose worth is open is shown too (ADR-049). "If accepted" then means the
worst case: a person calls every such value a supplier specification, without reading. A value
labelled NOT_DECLARED then counts as a false PASS, although a person may decide so.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import score_labelled_documents as labels
import spec_llm_pilot as llm

from llm_gateway import LLMGateway
from spec_compliance.assessment.benchmark import approve, judge
from spec_compliance.assessment.requirements import register_spec
from spec_compliance.llm_fallback import (
    PROMPT_VERSION,
    FallbackResult,
    ReplyStore,
    combined,
    run_fallback,
)
from spec_compliance.llm_fallback.combined import run_combined
from spec_compliance.llm_fallback.fields_checks import is_alarm
from spec_compliance.llm_fallback.fields_request import VERSION
from spec_compliance.llm_fallback.worth import handling, pass_rule
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.extract import Extraction


def record(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "doc_id": doc["doc_id"],
        "file": doc["file"],
        "genre": doc["document_type"],
        "target_variants": {doc["material"]: doc["variant"]},
        "target_product": doc["product"],
        "facts": [labels.fact_of(i) for i in doc["items"]],
    }


def as_specification(ext: Extraction | None, kinds: dict[str, str]) -> Extraction | None:
    """The value as if a person had called it a supplier specification."""
    if ext is None or ext.authority != "UNDECLARED" or ext.value is None:
        return ext
    value, kind = dict(ext.value), kinds.get(ext.ctq_id)
    if value["comparator"] == "POINT" and kind in ("MIN", "MAX"):
        side = "lower" if kind == "MIN" else "upper"
        value |= {"comparator": kind, side: value.pop("value")}
    return replace(ext, authority="GUARANTEED", value=value)


def judge_document(
    doc: dict[str, Any], prepared: dict[str, Any], res: FallbackResult
) -> list[dict[str, Any]]:
    rec, register = prepared["rec"], str(labels.REGISTER)
    spec = register_spec(labels.REGISTER, doc["material"], doc["variant"], datetime.now(UTC))
    kinds = {r.parameter: r.value_kind.value for r in approve(spec)}
    offered = [as_specification(res.suggestions.get(e.ctq_id), kinds) or e for e in res.extractions]
    alone = {r["ctq_id"]: r["got"] for r in judge(rec, register, res.extractions)["rows"]}
    unread = {r["ctq_id"]: r["got"] for r in judge(rec, register, offered)["rows"]}
    facts = {f["ctq_id"]: f for f in rec["facts"]}
    asked = {i.ctq_id: i for i in res.audit.items}
    own = {e.ctq_id: e for e in res.extractions if e.status == "STATED" and e.value is not None}
    rows = []
    for label in doc["items"]:
        item = label["item_id"]
        said, shown = asked.get(item), res.suggestions.get(item)
        rows.append(
            {
                "doc_id": doc["doc_id"],
                "material": doc["material"],
                "item_id": item,
                "status": label["status"],
                "basis": label.get("basis"),
                "want": label["expected"],
                "asked": said is not None,
                # Both readings are listed; a person sees the right one if it is among them.
                "both_hold_right": any(
                    labels.same_value(facts[item], x.value)
                    for x in getattr(res, "both", {}).get(item, ())
                ),
                "result": said.result if said else "NOT_SENT",
                "check": said.failed_check if said else res.audit.not_sent.get(item, ""),
                "warnings": [w[0] for w in said.warnings] if said else [],
                "alarm": is_alarm(said.warnings) if said else False,  # levels: ADR-059
                "answer": said.answer if said else None,
                "role": ((said.answer if said else None) or {}).get("role"),
                "shown": shown is not None,
                "shown_right": shown is not None and labels.same_value(facts[item], shown.value),
                # Read by the rules or used without a doubt.
                "read": item in own,
                "read_right": item in own and labels.same_value(facts[item], own[item].value),
                "alone": alone[item],
                "if_accepted": unread[item],
                "alone_false_pass": label["expected"] is not None
                and alone[item] == "PASS" != label["expected"],
            }
        )
    return rows


def cost_fields(prepared: list[dict[str, Any]], gw: LLMGateway) -> dict[str, Any]:
    """The free estimate for the second design: reserve and size of the requests."""
    built = [combined.prepare(d["job"], labels.REGISTER, llm.CONFIG) for d in prepared]
    sent = [b for b in built if not isinstance(b, str) and b[3] is not None]
    return {
        "documents": len(prepared),
        "requests": len(sent),
        "items": sum(len(b[1]) for b in sent),
        "characters": sum(len(b[3].request.input_text) for b in sent if b[3]),
        "usd_worst_case_reserve": round(
            sum(gw.preflight_reserve_micro(b[3].request) for b in sent if b[3]) / 1e6, 4
        ),
    }


def totals(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for r in rows:
        stated, compared = r["status"] == "STATED", r["want"] is not None
        for c in (out["all"], out[r["material"]]):
            c["items"] += 1
            c["stated"] += stated
            c["asked"] += r["asked"]
            c["answerable"] += r["asked"] and stated
            claimed = (r["answer"] or {}).get("answer") == "STATED"
            c["claimed_on_unclear"] += claimed and r["status"] == "UNCLEAR"
            c["claimed_on_not_stated"] += claimed and r["status"] == "NOT_STATED"
            c["shown"] += r["shown"]
            c["shown_right"] += r["shown_right"]
            if r["shown"]:
                level = "alarm" if r["alarm"] else "note" if r["warnings"] else "no_warning"
                c[f"{level}_{'right' if r['shown_right'] else 'not_right'}"] += 1
            c["shown_without_warning"] += r["result"] == "FILLED"
            c["filled_wrong"] += r["result"] == "FILLED" and not r["shown_right"]
            c["decidable"] += r["want"] in labels.DECIDED
            for key in ("alone", "if_accepted"):
                c[f"{key}_right"] += r[key] in labels.DECIDED and r[key] == r["want"]
                c[f"{key}_false_pass"] += compared and r[key] == "PASS" != r["want"]
                c[f"{key}_false_fail"] += compared and r[key] == "FAIL" != r["want"]
    return {k: dict(v) for k, v in out.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--approved-cap-usd", type=Decimal, help="the cap the Owner approved")
    ap.add_argument("--design", choices=("text", "fields"), default="text", help="ADR-058")
    ap.add_argument("--stored", action="store_true", help="score the stored replies again: free")
    args = ap.parse_args()
    docs, hashes = labels.load(args.folder)
    if json.loads((args.folder / labels.LOCK).read_text("utf-8")) != hashes:
        raise SystemExit("changed since it was locked")
    with ProcessPoolExecutor(8) as pool:
        prepared = list(pool.map(llm.prepare, [(str(args.folder), record(d)) for d in docs]))
    fields = args.design == "fields"
    run = run_combined if fields else run_fallback
    print(json.dumps((cost_fields if fields else llm.cost)(prepared, llm.gateway(None))))
    target, cap = args.out / "results.json", args.approved_cap_usd
    if args.stored:
        # A missing reply must stop here, before the gateway reserves money in the ledger.
        os.environ["MSA_LLM_KILL_SWITCH"] = "1"
        gw = llm.gateway(None)
    elif cap is None:
        return 0
    else:
        if target.exists():
            raise SystemExit("already scored: use --stored")
        if not 0 < cap <= 1 or llm.gateway(None).kill_switch_active():
            raise SystemExit("cap out of range, or the kill switch is on: nothing was sent")
        gw = llm.gateway(cap)
    args.out.mkdir(parents=True, exist_ok=True)
    store = ReplyStore(args.out / "replies")
    with ThreadPoolExecutor(4) as threads:
        results = list(
            threads.map(lambda d: run(gw, d["job"], labels.REGISTER, llm.CONFIG, store), prepared)
        )
    rows = [
        r
        for d, p, res in zip(docs, prepared, results, strict=True)
        for r in judge_document(d, p, res)
    ]
    report: dict[str, Any] = {
        "evidence_class": "PUBLIC_PROXY",
        "model": llm.CONFIG.model,
        "effort": llm.CONFIG.reasoning_effort,
        "design": args.design,
        "prompt": VERSION[0] if fields else PROMPT_VERSION,
        "prompts_of_the_replies": dict(
            Counter(r.audit.prompt_version for r in results if r.audit.source != "NONE")
        ),
        "extractor_version": V3_EXTRACTOR_VERSION,
        "truth_sha256": hashes["truth.jsonl"],
        "cost_usd": sum(r.audit.actual_micro_usd for r in results) / 1e6,
        "input_tokens": sum(r.audit.input_tokens for r in results),
        "output_tokens": sum(r.audit.output_tokens for r in results),
        "calls": sum(r.audit.source == "CALL" for r in results),
        "problems": dict(Counter(r.audit.problem for r in results if r.audit.problem)),
        "handling": handling(rows),
        "rule": pass_rule(rows),
        "totals": totals(rows),
        "results": dict(Counter(f"{r['status']} {r['result']}" for r in rows)),
        "checks": dict(Counter(r["check"] for r in rows if r["result"] == "REJECTED")),
        "warnings": dict(Counter(w for r in rows for w in r["warnings"])),
    }
    name = "stored.json" if args.stored else "results.json"
    text = json.dumps(report | {"rows": rows}, ensure_ascii=False, indent=1)
    (args.out / name).write_text(text + "\n", "utf-8")
    print(json.dumps(report, indent=1))
    print(json.dumps(report["rule"], indent=1))
    print(f"rule {'met' if report['rule']['passed'] else 'NOT met'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
