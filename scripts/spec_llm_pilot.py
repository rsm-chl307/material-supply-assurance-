"""Estimate, connection test and pilot of the LLM fallback (MVP step 5). SYNTHETIC documents.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/spec_llm_pilot.py estimate          # free, no network
    uv run --no-sync python ../../scripts/spec_llm_pilot.py connect --approved-cap-usd 0.03
    uv run --no-sync python ../../scripts/spec_llm_pilot.py pilot --approved-cap-usd <cap>

``connect`` and ``pilot`` cost money. Run them only with the Owner's approval of that run, and
give the approved cap: the run stops there, whatever the general budget still allows. They need
OPENAI_API_KEY, optionally OPENAI_PROJECT, and MSA_LLM_KILL_SWITCH=0 for this one command.
Replies are stored: ``pilot --stored`` scores changed checks again without any call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data/processed/spec-llm"
os.environ.setdefault("MSA_SPEC_READ_CACHE", str(ROOT / "data/processed/spec-dev/read-cache"))

from llm_gateway import LLMGateway, LLMRequest, PriceTable  # noqa: E402
from llm_gateway.budget import BudgetConfig  # noqa: E402
from llm_gateway.ledger import SqliteLedger  # noqa: E402
from llm_gateway.pricing import default_price_table_path  # noqa: E402
from llm_gateway.provider import ProviderRequest, ProviderResponse  # noqa: E402
from llm_gateway.providers.openai_responses import OpenAIResponsesClient  # noqa: E402
from spec_compliance.assessment.benchmark import SUPPLIER_GENRES, judge  # noqa: E402
from spec_compliance.assessment.products import extract_own  # noqa: E402
from spec_compliance.llm_fallback import (  # noqa: E402
    PROMPT_VERSION,
    FallbackResult,
    Job,
    ModelConfig,
    ReplyStore,
    run_fallback,
)
from spec_compliance.llm_fallback.request import build_request  # noqa: E402
from spec_compliance.llm_fallback.select import rules_view, select  # noqa: E402
from spec_compliance.v3.benchmark import _query  # noqa: E402
from spec_compliance.v3.read_cache import read_for_benchmark  # noqa: E402
from spec_compliance.v3.score import value_ok  # noqa: E402

REGISTER = ROOT / "data/synthetic/spec-corpus-v3-small-3.2.0/truth/ctq_register.json"
CONFIG = ModelConfig(model="gpt-6-luna")
SCAN = ("small-holdout-s4001-scan",)
NEW = ("standard-holdout6-s8401", "standard-holdout6-s8402")
KNOWN = ("standard",)
SIZE = 20  # documents per group
# Share of characters per token; hidden reasoning tokens per document: low / likely / high.
LATIN, CJK, REASONING = 3.2, 0.77, (300, 1000, 3000)
ANSWER = 60


class NoClient:
    def send(self, request: ProviderRequest) -> ProviderResponse:
        raise AssertionError("an estimate never calls the provider")


def documents(names: tuple[str, ...]) -> list[tuple[str, dict[str, Any]]]:
    """Supplier documents in an order that depends only on their names."""
    out = []
    for name in names:
        corpus = ROOT / f"data/synthetic/spec-corpus-v3-{name}-3.2.0"
        for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8"):
            rec = json.loads(line)
            if rec["genre"] in SUPPLIER_GENRES:
                out.append((str(corpus), rec))
    return sorted(
        out, key=lambda d: hashlib.sha256((d[0][-40:] + d[1]["doc_id"]).encode()).digest()
    )


def prepare(item: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    corpus, rec = item
    doc = read_for_benchmark(Path(corpus) / rec["file"])
    query = _query(rec)
    exts = extract_own(doc, REGISTER, query)
    view = rules_view(doc, REGISTER, query)
    facts = {f["ctq_id"]: f for f in rec["facts"]}
    out: dict[str, Any] = {"corpus": corpus, "rec": rec, "job": Job(doc, query, exts), "open": []}
    if isinstance(view, str):
        return out | {"why": view}
    items, _ = select(view, exts)
    out["open"] = [c.ctq_id for c in items]
    out["stated"] = [
        c.ctq_id for c in items if (facts.get(c.ctq_id) or {}).get("status") == "STATED"
    ]
    if items:
        text = build_request(view, items, CONFIG).request.input_text
        cjk = sum(ord(ch) > 0x2E7F for ch in text)
        out["tokens"] = round((len(text) - cjk) / LATIN + cjk / CJK)
    return out


def choose(prepared: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """20 scans, 20 in layouts the rules do not know, 20 where the answer is "not stated"."""
    scans = [d for d in prepared["scan"] if d["open"]]
    new = [d for d in prepared["new"] if d.get("stated")]
    absent = [d for d in prepared["known"] if d["open"] and not d["stated"]]
    by_layout: dict[str, list[dict[str, Any]]] = {}
    for d in new:
        by_layout.setdefault(d["rec"]["layout"], []).append(d)
    mixed = []  # the layouts take turns
    while by_layout and len(mixed) < SIZE:
        for key in sorted(by_layout):
            mixed.append(by_layout[key].pop(0))
            if not by_layout[key]:
                del by_layout[key]
    return {"scan": scans[:SIZE], "new_layout": mixed[:SIZE], "not_stated": absent[:SIZE]}


def choose_again() -> dict[str, list[dict[str, Any]]]:
    """The documents of the last paid run, without reading all the others first."""
    names = json.loads((WORK / "chosen.json").read_text("utf-8"))
    known = {(c, r["doc_id"]): (c, r) for c, r in documents((*SCAN, *NEW, *KNOWN))}
    todo = [known[str(ROOT / c), doc] for v in names.values() for c, doc in v]
    with ProcessPoolExecutor(min(10, os.cpu_count() or 2)) as pool:
        ready = iter(list(pool.map(prepare, todo, chunksize=2)))
    out = {group: [next(ready) for _ in v] for group, v in names.items()}
    return {group: [d for d in v if d["open"]] for group, v in out.items()}  # scans are not sent


def prepare_all() -> dict[str, list[dict[str, Any]]]:
    out = {}
    with ProcessPoolExecutor(min(10, os.cpu_count() or 2)) as pool:
        for key, names in (("scan", SCAN), ("new", NEW), ("known", KNOWN)):
            docs = documents(names)
            out[key] = list(pool.map(prepare, docs, chunksize=4))
    return out


def gateway(cap: Decimal | None) -> LLMGateway:
    """``cap`` limits this run; without it no call is possible."""
    WORK.mkdir(parents=True, exist_ok=True)
    ledger = SqliteLedger(WORK / "ledger.sqlite3")
    example = ROOT / "packages/llm-gateway/config/budget.example.toml"
    budget = BudgetConfig.from_toml(example)
    client: Any = NoClient()
    if cap is not None:
        spent = Decimal(ledger.committed_micro()) / 1_000_000
        limit = min(budget.global_lifetime_usd, spent + cap)
        budget = replace(
            budget,
            global_lifetime_usd=limit,
            global_daily_usd=limit,
            per_user_daily_usd=limit,
            per_agent_daily_usd=limit,
            per_request_max_usd=min(budget.per_request_max_usd, limit),
            max_attempts=2,
        )
        client = OpenAIResponsesClient(
            os.environ.get("OPENAI_API_KEY", ""), os.environ.get("OPENAI_PROJECT") or None
        )
    prices = PriceTable.from_toml(default_price_table_path())
    return LLMGateway(client, ledger, prices, budget)


def cost(docs: list[dict[str, Any]], gw: LLMGateway) -> dict[str, Any]:
    price = PriceTable.from_toml(default_price_table_path()).models[CONFIG.model]
    sent = [d for d in docs if d["open"]]
    tokens = sum(d["tokens"] for d in sent)
    items = sum(len(d["open"]) for d in sent)
    # Priced per request: a sum of all tokens would count as one very long request.
    usd = [
        round(
            sum(
                price.cost_micro(
                    d["tokens"],
                    len(d["open"]) * ANSWER + r,
                    cache_write_input_tokens=d["tokens"],
                )
                for d in sent
            )
            / 1e6,
            3,
        )
        for r in REASONING
    ]
    reserve = 0
    for d in sent:
        view = rules_view(d["job"].doc, REGISTER, d["job"].query)
        assert not isinstance(view, str)
        asked = select(view, d["job"].extractions)[0]
        reserve += gw.preflight_reserve_micro(build_request(view, asked, CONFIG).request)
    return {
        "documents": len(docs),
        "requests": len(sent),
        "open_items": items,
        "answerable": sum(len(d.get("stated", [])) for d in sent),
        "input_tokens_estimated": tokens,
        "usd_low_likely_high": usd,
        "usd_worst_case_reserve": round(reserve / 1e6, 4),
    }


def estimate() -> int:
    prepared = prepare_all()
    chosen = choose(prepared)
    gw = gateway(None)
    out = {k: cost(v, gw) for k, v in chosen.items()}
    out["pilot"] = cost([d for v in chosen.values() for d in v], gw)
    out["full_round_new_layouts"] = cost(prepared["new"], gw)
    print(json.dumps(out, indent=1))
    return 0


def connect(gw: LLMGateway) -> int:
    """V7: does the project reach the model? V8: does one document come back as agreed?"""
    text = "Reply with the word OK."
    payload = {
        "model": CONFIG.model,
        "input": text,
        "max_output_tokens": 300,
        "store": False,
        "reasoning": {"effort": CONFIG.reasoning_effort},
    }
    r = gw.call(LLMRequest(CONFIG.user_id, CONFIG.agent, CONFIG.model, text, payload, 300))
    print("V7", r.response.status.value, dict(r.response.raw_meta), r.response.usage)
    print("V7 cost USD", r.actual_micro / 1e6)
    d = next(p for p in map(prepare, documents(NEW)) if p.get("stated"))
    result = run_fallback(gw, d["job"], REGISTER, CONFIG, ReplyStore(WORK / "replies"))
    audit = result.audit
    print(
        "V8", audit.source, audit.problem or "valid reply", Counter(i.result for i in audit.items)
    )
    print("V8 cost USD", audit.actual_micro_usd / 1e6)
    return 1 if audit.problem else 0


def right(d: dict[str, Any], item: str, res: FallbackResult) -> bool:
    fact = next(f for f in d["rec"]["facts"] if f["ctq_id"] == item)
    return value_ok(fact, res.suggestions[item].value)


def pilot(gw: LLMGateway, stored: bool = False) -> int:
    chosen = choose_again() if stored else choose(prepare_all())
    docs = [(group, d) for group, v in chosen.items() for d in v]
    if not stored:
        names = {
            g: [(str(Path(d["corpus"]).relative_to(ROOT)), d["rec"]["doc_id"]) for d in v]
            for g, v in chosen.items()
        }
        (WORK / "chosen.json").write_text(json.dumps(names), "utf-8")
    store = ReplyStore(WORK / "replies")
    with ThreadPoolExecutor(4) as pool:
        results = list(
            pool.map(lambda g: run_fallback(gw, g[1]["job"], REGISTER, CONFIG, store), docs)
        )
    report: dict[str, Counter[str]] = {g: Counter() for g in chosen}
    details = []
    for (group, d), res in zip(docs, results, strict=True):
        c, rec = report[group], d["rec"]
        before = {r["ctq_id"]: r for r in judge(rec, str(REGISTER), d["job"].extractions)["rows"]}
        after = {r["ctq_id"]: r for r in judge(rec, str(REGISTER), res.extractions)["rows"]}
        offered = [res.suggestions.get(e.ctq_id, e) for e in res.extractions]
        blind = {r["ctq_id"]: r for r in judge(rec, str(REGISTER), offered)["rows"]}
        c["documents"] += 1
        c["cost_micro_usd"] += res.audit.actual_micro_usd
        c["calls_failed"] += bool(res.audit.problem)
        for item in res.audit.items:
            b, a = before[item.ctq_id], after[item.ctq_id]
            stated = item.ctq_id in d["stated"]
            claimed = (item.answer or {}).get("answer") == "STATED"
            c["asked"] += 1
            c["answerable"] += stated
            c["invented_by_model"] += claimed and not stated
            c["invented_and_accepted"] += item.result == "FILLED" and not stated
            c["accepted"] += item.result == "FILLED"
            # What the person would see, and what happens if they accept everything unread.
            if item.ctq_id in res.suggestions:
                s = blind[item.ctq_id]
                c["shown"] += 1
                c["shown_right"] += stated and right(d, item.ctq_id, res)
                c["shown_wrong"] += not (stated and right(d, item.ctq_id, res))
                c["unread_false_pass"] += s["got"] == "PASS" != s["want"]
                c["unread_false_fail"] += s["got"] == "FAIL" != s["want"]
            c["answerable_accepted"] += item.result == "FILLED" and stated
            c["wrong_basis"] += a["wrong_basis"]
            c["false_pass"] += a["got"] == "PASS" != a["want"]
            c["false_fail"] += a["got"] == "FAIL" != a["want"]
            c["newly_right"] += b["got"] != b["want"] == a["got"]
            if item.result != "NOT_STATED" or stated:
                details.append(
                    {
                        "group": group,
                        "corpus": Path(d["corpus"]).name,
                        "doc": rec["doc_id"],
                        "item": item.ctq_id,
                        "result": item.result,
                        "check": item.failed_check,
                        "warnings": item.warnings,
                        "shown_right": item.ctq_id in res.suggestions
                        and stated
                        and right(d, item.ctq_id, res),
                        "want": a["want"],
                        "got": a["got"],
                        "stated": stated,
                        "answer": item.answer,
                    }
                )
    total = sum(report.values(), Counter())
    out = {
        "at": datetime.now(UTC).isoformat(),
        "model": CONFIG.model,
        "effort": CONFIG.reasoning_effort,
        "prompt": PROMPT_VERSION,
        "groups": {k: dict(v) for k, v in report.items()},
        "total": dict(total),
    }
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "pilot.json").write_text(json.dumps(out | {"items": details}, indent=1), "utf-8")
    print(json.dumps(out, indent=1))
    share = total["shown_right"] / max(total["answerable"], 1)
    ok = not total["false_pass"] and not total["wrong_basis"] and share >= 0.5
    print(f"right value shown for {share:.0%} of the answerable items (goal 50%)")
    print(f"stop rule {'met' if ok else 'NOT met'}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("estimate", "connect", "pilot"))
    ap.add_argument("--approved-cap-usd", type=Decimal, help="the cap the Owner approved")
    ap.add_argument("--stored", action="store_true", help="pilot from stored replies: free")
    args = ap.parse_args()
    if args.what == "estimate":
        return estimate()
    if args.what == "pilot" and args.stored:
        return pilot(gateway(None), stored=True)
    if args.approved_cap_usd is None or not 0 < args.approved_cap_usd <= Decimal("4.5"):
        ap.error("a paid run needs the cap the Owner approved")
    if gateway(None).kill_switch_active():
        print("The kill switch is on: nothing was sent.")
        return 2
    gw = gateway(args.approved_cap_usd)
    return connect(gw) if args.what == "connect" else pilot(gw)


if __name__ == "__main__":
    sys.exit(main())
