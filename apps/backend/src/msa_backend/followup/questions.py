"""What the buyer asks material control about the changes that suppliers want."""

from __future__ import annotations

from followup_contracts import Decision, ReplyComparison
from followup_contracts.chase import InternalQuestion

from msa_backend.followup.store import FollowupStore


def internal_questions(store: FollowupStore) -> list[InternalQuestion]:
    """Every change that a buyer passed on and has not decided since, oldest reply first.

    A question that was answered stays in the list with its answer until the buyer decides."""
    out = []
    for reply_id in store.names("replies"):
        record = store.read(f"replies/{reply_id}")
        if record["status"] == "DONE" or record.get("lines_answered_by"):
            continue  # finished, or a newer reply took its place
        comparison = ReplyComparison.model_validate(record["comparison"])
        for line in comparison.lines:
            for d in line.differences:
                if d.decision is not Decision.ASK_INTERNAL:
                    continue
                out.append(
                    InternalQuestion(
                        reply_id=reply_id,
                        supplier_name=record["supplier_name"],
                        po_id=line.po_id,
                        line_no=line.line_no,
                        material_id=line.material_id,
                        field=d.field,
                        ordered=d.ordered,
                        replied=d.replied,
                        stop_date=line.stop_date,
                        answer=d.internal_answer,
                    )
                )
    return out
