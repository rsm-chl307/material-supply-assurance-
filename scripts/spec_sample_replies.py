"""Replies of the model for the standard samples of the website, second design (ADR-058).

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/spec_sample_replies.py                          # free
    uv run --no-sync python ../../scripts/spec_sample_replies.py --approved-cap-usd 0.03  # PAID

The paid run needs the Owner's approval, OPENAI_API_KEY and MSA_LLM_KILL_SWITCH=0 for this one
command. Only the SYNTHETIC samples are sent. A document that has its reply is not sent again.
The keys go into ``REPLY_KEYS`` of ``build_spec_samples.py``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from decimal import Decimal

import spec_llm_pilot as llm

from spec_compliance.assessment.review import Choice, cached_document, extractions
from spec_compliance.llm_fallback import Job, ReplyStore
from spec_compliance.llm_fallback.combined import dry_run_combined, run_combined

SAMPLES = llm.ROOT / "data/processed/spec-web/samples"
MAX_CAP = Decimal("0.10")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--approved-cap-usd", type=Decimal, help="the cap the Owner approved")
    cap = ap.parse_args().approved_cap_usd
    info = json.loads((SAMPLES / "samples.json").read_text("utf-8"))
    if info["evidence_class"] != "SYNTHETIC":
        raise SystemExit("only SYNTHETIC samples may be sent")
    register, store = SAMPLES / "ctq_register.json", ReplyStore(llm.WORK / "replies")
    jobs = {}
    for s in info["samples"]:
        if s["group"] == "standard":
            path = SAMPLES / s["file"]
            query, found = extractions(path, register, Choice(**s["choice"]))
            jobs[s["id"]] = Job(cached_document(path), query, found)
    need = dry_run_combined(llm.gateway(None), list(jobs.values()), register, llm.CONFIG, store)
    print(f"{need.requests} calls, at most US${need.reserve_micro_usd / 1e6:.4f}")
    if cap is None or not need.requests:
        gw = llm.gateway(None)
        if need.requests:
            return 0
    else:
        gw = llm.gateway(cap)
        if not 0 < cap <= MAX_CAP or gw.kill_switch_active():
            raise SystemExit("cap out of range, or the kill switch is on: nothing was sent")
    spent = 0
    for name, job in jobs.items():
        r = run_combined(gw, job, register, llm.CONFIG, store)
        spent += r.audit.actual_micro_usd
        kinds = dict(Counter(i.result for i in r.audit.items))
        print(name, r.audit.request_key, r.audit.source, r.audit.problem or "ok", kinds)
    print(f"spent US${spent / 1e6:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
