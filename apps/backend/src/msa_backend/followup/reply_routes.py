"""Flow B over HTTP: a supplier's message, the decisions of the buyer, report and draft.

The text of a message is untrusted and is not stored. It stays in the memory of this process only
until the supplier is chosen, for a message whose supplier the program does not recognise.

Error codes; the website translates them (all others: order_followup/replies/report.py):
  no_orders               409  no open orders are imported yet
  message_empty           422  neither subject nor text
  supplier_missing        409  the supplier has to be chosen first
  supplier_known          409  the supplier is known already
  supplier_not_found      404  no such supplier in the open orders
  message_not_kept        409  the text is gone (program restarted); paste it again
  reply_not_found         404  no such reply
  reply_done              409  the reply is finished and cannot be changed
  reply_not_waiting       409  only a waiting reply is closed by hand
  line_not_found          404  the supplier has no such open order line
  index_not_found         404  no such sentence in `not_assigned` or `other_sentences`
  line_missing            422  neither an order line nor "ignore" was given
  nothing_entered         422  a correction without delivery and price
  date_missing            422  a delivery without a date
  quantity_missing        422  several deliveries, and one has no quantity
  difference_not_found    404  the line has no such difference
  not_assigned_open       409  sentences wait to be assigned or ignored
  decision_missing        409  a difference has no decision
  sentence_undecided      409  a price, percentage, surcharge or cancellation has no decision
  price_undecided         409  an uncertain price: enter it (/lines), or ask (/decisions, ASK_BACK)
  price_not_known         409  an uncertain price can only be asked back; to accept it, enter it
  reply_not_done          409  only a finished reply is opened again
  nothing_suggested       409  the line has no suggested delivery to confirm
  not_asked               409  the buyer did not ask material control about this difference
  not_done                409  report and result exist after "done"
Codes of all routes: header_missing, origin_not_allowed (403), validation_error (422).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from followup_contracts import (
    ChaseList,
    Decision,
    Delivery,
    Difference,
    DifferenceField,
    InternalAnswer,
    InternalReport,
    LineResult,
    LineStatus,
    MessageWarning,
    OpenPoLine,
    PromisedDate,
    PromiseSource,
    ReplyComparison,
    SupplierDraft,
    Topic,
)
from followup_contracts.erp import Price, Text
from order_followup.chase.calculate import promise_groups, receipts_of
from order_followup.replies import (
    NEED_DECISION,
    Question,
    assign_line,
    build_draft,
    build_report,
    compare_message,
    correct_line,
    is_open,
    open_quantity,
    plan,
    price_open,
    promises_for,
    read_message,
    says_difficult,
    show,
)
from pydantic import BaseModel, ConfigDict, Field

from msa_backend.errors import ApiError
from msa_backend.followup.app import store_of
from msa_backend.followup.chase_routes import chase_list, undated_of
from msa_backend.followup.store import FollowupStore

UNKNOWN_SUPPLIER = "UNKNOWN"
MAX_WAITING_TEXTS = 50
Language = Literal["zh-TW", "en"]


Store = Annotated[FollowupStore, Depends(store_of)]
router = APIRouter()


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MessageBody(Body):
    body: str = Field(max_length=100_000)
    subject: str = Field(default="", max_length=500)
    received_on: date
    supplier_id: str | None = Field(default=None, min_length=1, max_length=64)
    attachments: list[Annotated[str, Field(max_length=300)]] = Field(default=[], max_length=100)


class SupplierBody(Body):
    supplier_id: str


class AssignBody(Body):
    index: int = Field(ge=0)
    po_id: str | None = None
    line_no: int | None = None
    ignore: bool = False


class LineBody(Body):
    po_id: str
    line_no: int
    deliveries: list[Delivery] = Field(max_length=50)
    unit_price: Price | None = None
    by: Text | None = None


class OneLine(Body):
    po_id: str
    line_no: int


class ConfirmBody(Body):
    lines: list[OneLine] = Field(min_length=1, max_length=500)


class SentenceBody(Body):
    index: int = Field(ge=0)
    decision: Literal["ASK_BACK", "NOTED"]


class AnswerBody(Body):
    po_id: str
    line_no: int
    field: DifferenceField
    acceptable: bool
    note: str = Field(default="", max_length=500)
    by: Text


class OneDecision(Body):
    po_id: str
    line_no: int
    field: DifferenceField
    decision: Decision | None  # None takes a decision back


class DecisionsBody(Body):
    decisions: list[OneDecision] = Field(max_length=500)
    by: Text


class DoneBody(Body):
    by: Text


def _load(store: FollowupStore, reply_id: str) -> dict[str, Any]:
    known = re.fullmatch(r"R-\d{4,9}", reply_id)
    record = store.read(f"replies/{reply_id}") if known else None
    if record is None:
        raise ApiError(404, "reply_not_found", "There is no such reply")
    return dict(record)


def _load_open(store: FollowupStore, reply_id: str) -> dict[str, Any]:
    record = _load(store, reply_id)
    if record["status"] == "DONE":
        raise ApiError(409, "reply_done", "This reply is finished and cannot be changed")
    if record["supplier_id"] is None:
        raise ApiError(409, "supplier_missing", "Choose the supplier first")
    return record


def _schedules(record: dict[str, Any], po_id: str, line_no: int) -> list[OpenPoLine]:
    orders = [OpenPoLine.model_validate(o) for o in record["orders"]]
    schedules = [o for o in orders if o.po_id == po_id and o.line_no == line_no]
    if not schedules:
        raise ApiError(404, "line_not_found", "This supplier has no such open order line")
    return schedules


def _answer(record: dict[str, Any]) -> dict[str, Any]:
    keys = ["reply_id", "status", "supplier_id", "supplier_name", "received_on", "comparison"]
    keys += ["orders", "candidates", "materials", "not_calculated"]
    comparison = ReplyComparison.model_validate(record["comparison"])
    waiting_for = _waiting_for(record, comparison)
    closed_by = record.get("closed_by")
    return {
        **{key: record[key] for key in keys},
        "waiting_for": waiting_for,
        "closed_by": closed_by,
        "price_asked": record.get("price_asked", []),
    }


def _waiting_for(record: dict[str, Any], comparison: ReplyComparison) -> list[str]:
    """Whose turn it is, and whether an attachment is missing. Empty for a waiting reply:
    material control answered, the buyer decides."""
    out = []
    if record["status"] == "WAITING":
        # A refusal is no agreement: the supplier has to answer it, too.
        asked = any(s.decision == "ASK_BACK" for s in comparison.other_sentences)
        if not record.get("lines_answered_by"):  # by a newer reply
            for line in comparison.lines:
                decisions = {d.decision for d in line.differences}
                asked = asked or is_open(line)
                asked = asked or bool(decisions & {Decision.ASK_BACK, Decision.REFUSE})
        if asked:
            out.append("SUPPLIER")
        if comparison.missing_attachments:
            out.append("ATTACHMENT")
    if record["status"] != "DONE" and not record.get("lines_answered_by"):
        for line in comparison.lines:
            for d in line.differences:
                if d.decision is Decision.ASK_INTERNAL and d.internal_answer is None:
                    out.append("MATERIAL_CONTROL")
    return list(dict.fromkeys(out))


def _confirmed_before(
    store: FollowupStore, record: dict[str, Any], lines: tuple[LineResult, ...]
) -> list[LineResult]:
    """For lines that the message does not name: the day on which an earlier reply confirmed the
    values known today. The newest earlier reply that speaks of the line counts."""
    before = []
    if any(line.status is LineStatus.NOT_MENTIONED for line in lines):
        for reply_id in store.names("replies"):
            other = store.read(f"replies/{reply_id}")
            same_supplier = other["supplier_id"] == record["supplier_id"]
            order = (other["received_on"], reply_id)
            if same_supplier and order < (record["received_on"], record["reply_id"]):
                before.append((order, other))
    before.sort(key=lambda x: x[0], reverse=True)

    promises = store.promises()
    out = []
    for line in lines:
        confirmed_on = None
        for _, other in before if line.status is LineStatus.NOT_MENTIONED else []:
            comparison = ReplyComparison.model_validate(other["comparison"])
            key = (line.po_id, line.line_no)
            said = next((n for n in comparison.lines if (n.po_id, n.line_no) == key), None)
            if said is None or said.status is LineStatus.NOT_MENTIONED:
                continue
            handled = other["status"] != "OPEN" and not said.unclear
            today = {s.schedule_no: s for s in _schedules(record, *key)}
            newest = {}  # what is known now for each schedule, and which reply gave it
            for number in today:
                groups = promise_groups(
                    [p for p in promises if (p.po_id, p.line_no, p.schedule_no) == (*key, number)]
                )
                newest[number] = groups[-1] if groups else []
            if handled and said.status is LineStatus.SAME:
                then = {s.schedule_no: s for s in _schedules(other, *key)}
                # A part may have been received since, so the schedules left are compared.
                as_then = all(
                    number in then
                    and (then[number].due_date, then[number].ordered_qty)
                    == (s.due_date, s.ordered_qty)
                    for number, s in today.items()
                )
                split_since = any(len(group) > 1 for group in newest.values())
                if as_then and not split_since:
                    confirmed_on = date.fromisoformat(other["received_on"])
            elif handled and said.status is LineStatus.CHANGED:
                in_plan = (DifferenceField.DATE, DifferenceField.QUANTITY, DifferenceField.SPLIT)
                decisions = [d.decision for d in said.differences if d.field in in_plan]
                still_newest = all(
                    group and group[-1].reply_id == other["reply_id"] for group in newest.values()
                )
                accepted = all(d is Decision.ACCEPT for d in decisions)
                if decisions and accepted and still_newest:
                    confirmed_on = date.fromisoformat(other["received_on"])
            break
        out.append(line.model_copy(update={"confirmed_on": confirmed_on}))
    return out


def _save(
    request: Request, store: FollowupStore, record: dict[str, Any], comparison: ReplyComparison
) -> None:
    """Works out the stop dates again and stores the reply without the text of the message."""
    stop_date = getattr(request.app.state, "followup_stop_date", None)
    # A missing stop date means "none in sight" only if the material can be calculated at all.
    undetermined = {u.material_id for u in chase_list(store).undetermined}
    record["not_calculated"] = sorted(
        {n.material_id for n in comparison.lines if n.material_id in undetermined}
    )
    compared = tuple(_against_accepted_split(store, record, line) for line in comparison.lines)
    lines = []
    as_known: dict[str, date | None] = {}  # the stop dates without any change
    for line in _confirmed_before(store, record, compared):
        stop = None
        fields = {d.field for d in line.differences}
        extra: list[PromisedDate] = []
        if fields:
            schedules = _schedules(record, line.po_id, line.line_no)
            as_of = store.days()[-1]
            newest = _newest(store)
            extra = promises_for(schedules, line, fields, as_of, newest, record["reply_id"])
        if stop_date is not None and extra:
            stop = stop_date(line.material_id, extra)
        elif stop_date is not None:
            if line.material_id not in as_known:
                as_known[line.material_id] = stop_date(line.material_id, [])
            stop = as_known[line.material_id]
        # The words of an unchanged line are not needed any more.
        quote = None if line.status is LineStatus.SAME else line.quote
        lines.append(line.model_copy(update={"stop_date": stop, "quote": quote}))
    warnings = [w for w in comparison.warnings if w.code != "OLDER_MESSAGE"]
    warnings += _older_than_accepted(store, record, comparison)
    update = {"lines": tuple(lines), "old_text": "", "warnings": tuple(warnings)}
    stored = comparison.model_copy(update=update)
    record["comparison"] = stored.model_dump(mode="json")
    store.write(f"replies/{record['reply_id']}", record)


def _against_accepted_split(
    store: FollowupStore, record: dict[str, Any], line: LineResult
) -> LineResult:
    """After a split was accepted, a reply is compared with this split and not with the ERP.

    Otherwise a reply that goes back to the ERP date would look unchanged, and the split would
    go on counting."""
    said = [d for d in line.deliveries if d.promised_date is not None]
    if not said or line.status in (LineStatus.UNCLEAR, LineStatus.NOT_MENTIONED):
        return line
    snapshot = store.snapshot(store.days()[-1])
    history = [
        p
        for p in store.promises()
        if (p.po_id, p.line_no) == (line.po_id, line.line_no)
        and p.reply_id != record["reply_id"]  # what this reply gave itself does not count
    ]
    undated = undated_of(store, history)
    known: list[tuple[date, Decimal]] = []
    is_split = False
    for order in snapshot.orders:
        if (order.po_id, order.line_no) != (line.po_id, line.line_no):
            continue
        own = [p for p in history if p.schedule_no == order.schedule_no]
        groups = promise_groups(own)
        if groups and len(groups[-1]) > 1 and groups[-1][-1].reply_id is not None:
            is_split = True
        no_date = undated.get((order.po_id, order.line_no, order.schedule_no), Decimal(0))
        for receipt in receipts_of(order, own, snapshot.as_of, store.settings(), no_date):
            known.append((receipt.promised_date, receipt.quantity))
    if not is_split:
        return line

    total = sum((quantity for _, quantity in known), Decimal(0))
    if len(said) > 1 and any(d.quantity is None for d in said):
        return line.model_copy(update={"status": LineStatus.UNCLEAR, "differences": ()})
    deliveries = [d.model_copy(update={"quantity": d.quantity or total}) for d in said]
    ordered = plan(sorted(known))
    replied = plan(sorted((d.promised_date or date.max, d.quantity or total) for d in deliveries))
    in_plan = (DifferenceField.DATE, DifferenceField.QUANTITY, DifferenceField.SPLIT)
    differences = [d for d in line.differences if d.field not in in_plan]
    if ordered != replied:
        corrected_by = next((d.corrected_by for d in line.differences if d.corrected_by), None)
        split = Difference(
            field=DifferenceField.SPLIT,
            ordered=ordered,
            replied=replied,
            quote=line.quote or "-",
            corrected_by=corrected_by,
        )
        for d in line.differences:
            if d.field is DifferenceField.SPLIT and (d.ordered, d.replied) == (ordered, replied):
                split = d  # worked out before, perhaps with a decision
        differences.insert(0, split)
    status = LineStatus.UNCLEAR if line.unclear else LineStatus.SAME
    if differences:
        status = LineStatus.CHANGED
    update = {"status": status, "differences": tuple(differences), "deliveries": tuple(deliveries)}
    return line.model_copy(update=update)


def _older_than_accepted(
    store: FollowupStore, record: dict[str, Any], comparison: ReplyComparison
) -> list[MessageWarning]:
    """A message handled late: for its lines a person already accepted what came after it."""
    mentioned = set()
    for line in comparison.lines:
        if line.status is not LineStatus.NOT_MENTIONED:
            mentioned.add((line.po_id, line.line_no))
    later: dict[tuple[str, int], str] = {}
    received: dict[str, str] = {}
    same_day = set()  # only the day is known, so a person says which one is newer
    for p in store.promises():
        key = (p.po_id, p.line_no)
        if key not in mentioned or p.reply_id is None or p.reply_id == record["reply_id"]:
            continue
        if p.reply_id not in received:
            other = store.read(f"replies/{p.reply_id}")
            received[p.reply_id] = other["received_on"] if other else ""
        if received[p.reply_id] == record["received_on"]:
            same_day.add(key)
        if received[p.reply_id] > record["received_on"]:
            later[key] = max(later.get(key, ""), received[p.reply_id])
    out = []
    for (po_id, line_no), day in sorted(later.items()):
        out.append(MessageWarning(code="OLDER_MESSAGE", quote=f"{po_id} / {line_no}: {day}"))
    for po_id, line_no in sorted(same_day):
        out.append(MessageWarning(code="SAME_DAY_REPLY", quote=f"{po_id} / {line_no}"))
    return out


def _newest(store: FollowupStore) -> Any:
    """The date known today for a schedule: the last entry of the history."""
    newest = {(p.po_id, p.line_no, p.schedule_no): p.promised_date for p in store.promises()}

    def of(schedule: OpenPoLine) -> date:
        key = (schedule.po_id, schedule.line_no, schedule.schedule_no)
        return newest.get(key, schedule.due_date)

    return of


def _read(
    request: Request, store: FollowupStore, record: dict[str, Any], message: MessageBody
) -> dict[str, Any]:
    """Reads the message for the supplier of the record, stores the result and answers."""
    snapshot = store.snapshot(store.days()[-1])
    history: dict[tuple[str, int, int], list[PromisedDate]] = {}
    for p in store.promises():
        history.setdefault((p.po_id, p.line_no, p.schedule_no), []).append(p)
    own = []
    for order in snapshot.orders:
        if order.supplier_id != record["supplier_id"] or open_quantity(order) <= 0:
            continue
        # A date accepted before counts, although the ERP still shows the old one. Otherwise a
        # reply that goes back to the old date would look unchanged. (After a split: the ERP.)
        groups = promise_groups(history.get((order.po_id, order.line_no, order.schedule_no), []))
        newest = groups[-1] if groups else []
        if len(newest) == 1 and newest[0].source is not PromiseSource.ERP_EXPORT:
            known = newest[0]
            still_open = open_quantity(order)
            if known.quantity is not None:
                still_open = min(known.quantity, still_open)
            update = {
                "due_date": known.promised_date,
                "ordered_qty": order.received_qty + still_open,
            }
            order = order.model_copy(update=update)
        if open_quantity(order) > 0:
            own.append(order)
    reading = read_message(
        message.subject,
        message.body,
        tuple(message.attachments),
        message.received_on,
        own,
        snapshot.orders,
        snapshot.parts,
    )
    supplier_id = record["supplier_id"] or UNKNOWN_SUPPLIER
    comparison, candidates = compare_message(record["reply_id"], supplier_id, own, reading)
    record["orders"] = [o.model_dump(mode="json") for o in own]
    own_materials = {o.material_id for o in own}
    record["materials"] = {
        p.material_id: p.name for p in snapshot.parts if p.material_id in own_materials
    }
    record["candidates"] = []
    if record["supplier_id"] is None:
        # Which words belong to an order is not known yet: only the warnings are shown.
        understood = [
            s for s in comparison.other_sentences if s.code not in ("NOT_READ", "NOT_UNDERSTOOD")
        ]
        update = {"not_assigned": (), "other_sentences": tuple(understood)}
        comparison = comparison.model_copy(update=update)
        candidates = []
    for i, lines in enumerate(candidates):
        fitting = [{"po_id": po_id, "line_no": line_no} for po_id, line_no in lines]
        record["candidates"].append({"index": i, "lines": fitting})
    _save(request, store, record, comparison)
    answer = _answer(record)
    answer["comparison"] = {**answer["comparison"], "old_text": comparison.old_text}
    return answer


@router.get("/suppliers")
def suppliers(store: Store) -> list[dict[str, Any]]:
    days = store.days()
    found: dict[str, dict[str, Any]] = {}
    lines: dict[str, set[tuple[str, int]]] = {}
    for order in store.snapshot(days[-1]).orders if days else ():
        if open_quantity(order) > 0:
            found[order.supplier_id] = {"supplier_name": order.supplier_name}
            lines.setdefault(order.supplier_id, set()).add((order.po_id, order.line_no))
    out = []
    for supplier_id in sorted(found):
        name = found[supplier_id]["supplier_name"]
        count = len(lines[supplier_id])
        out.append({"supplier_id": supplier_id, "supplier_name": name, "open_lines": count})
    return out


@router.post("/replies")
def add_reply(message: MessageBody, request: Request, store: Store) -> dict[str, Any]:
    if not message.body.strip() and not message.subject.strip():
        raise ApiError(422, "message_empty", "The message has no text")
    with store.lock:
        days = store.days()
        if not days:
            raise ApiError(409, "no_orders", "Import the open orders first")
        orders = store.snapshot(days[-1]).orders
        names = {o.supplier_id: o.supplier_name for o in orders}

        if message.supplier_id is not None and message.supplier_id not in names:
            raise ApiError(404, "supplier_not_found", "There is no such supplier")

        # The supplier: as given, else by the order numbers, else by the name in the text.
        supplier_id = message.supplier_id
        if supplier_id is None:
            text = f"{message.subject}\n{message.body}".upper()
            of_orders = set()
            for order in orders:
                number = re.escape(order.po_id.upper())
                if re.search(rf"(?<![A-Z0-9]){number}(?!\d)", text):
                    of_orders.add(order.supplier_id)
            by_name = {s for s, name in names.items() if name.upper() in text}
            found = of_orders or by_name
            supplier_id = found.pop() if len(found) == 1 else None

        numbers = [int(name[2:]) for name in store.names("replies")]
        reply_id = f"R-{max(numbers, default=0) + 1:04d}"
        record: dict[str, Any] = {
            "reply_id": reply_id,
            "status": "OPEN",
            "supplier_id": supplier_id,
            "supplier_name": names.get(supplier_id, supplier_id) if supplier_id else None,
            "received_on": message.received_on.isoformat(),
            "promised": {},
            "decided_now": [],
            "result": None,
        }
        if supplier_id is None:
            texts = _waiting_texts(request)
            texts[reply_id] = message
            while len(texts) > MAX_WAITING_TEXTS:
                texts.pop(next(iter(texts)))
        return _read(request, store, record, message)


def _waiting_texts(request: Request) -> dict[str, MessageBody]:
    """Messages whose supplier is not known yet, in memory only."""
    state = request.app.state
    if not hasattr(state, "followup_waiting_texts"):
        state.followup_waiting_texts = {}
    texts: dict[str, MessageBody] = state.followup_waiting_texts
    return texts


@router.get("/replies")
def list_replies(store: Store) -> list[dict[str, Any]]:
    out = []
    for reply_id in store.names("replies"):
        record = store.read(f"replies/{reply_id}")
        comparison = ReplyComparison.model_validate(record["comparison"])
        statuses = [line.status for line in comparison.lines]
        # The orders the message speaks of.
        named = {n.po_id for n in comparison.lines if n.status is not LineStatus.NOT_MENTIONED}
        named |= {r.po_id for r in comparison.not_assigned if r.po_id is not None}
        orders = sorted(named)
        stops = [line.stop_date for line in comparison.lines if line.stop_date is not None]
        out.append(
            {
                "reply_id": reply_id,
                "supplier_name": record["supplier_name"],
                "received_on": record["received_on"],
                "status": record["status"],
                "waiting_for": _waiting_for(record, comparison),
                "closed_by": record.get("closed_by"),
                "orders": orders,
                "changed": statuses.count(LineStatus.CHANGED),
                "not_mentioned": statuses.count(LineStatus.NOT_MENTIONED),
                "unclear": statuses.count(LineStatus.UNCLEAR) + len(comparison.not_assigned),
                "warnings": len(comparison.warnings),
                "earliest_stop_date": min(stops).isoformat() if stops else None,
            }
        )
    return out


@router.get("/replies/{reply_id}")
def get_reply(reply_id: str, store: Store) -> dict[str, Any]:
    return _answer(_load(store, reply_id))


@router.post("/replies/{reply_id}/supplier")
def choose_supplier(
    reply_id: str, body: SupplierBody, request: Request, store: Store
) -> dict[str, Any]:
    with store.lock:
        record = _load(store, reply_id)
        if record["supplier_id"] is not None:
            raise ApiError(409, "supplier_known", "The supplier of this reply is known")
        names = {o.supplier_id: o.supplier_name for o in store.snapshot(store.days()[-1]).orders}
        if body.supplier_id not in names:
            raise ApiError(404, "supplier_not_found", "There is no such supplier")
        message = _waiting_texts(request).pop(reply_id, None)
        if message is None:
            raise ApiError(409, "message_not_kept", "The text is not stored. Paste it again")
        record["supplier_id"] = body.supplier_id
        record["supplier_name"] = names[body.supplier_id]
        return _read(request, store, record, message)


@router.post("/replies/{reply_id}/assign")
def assign(reply_id: str, body: AssignBody, request: Request, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])
        waiting = list(comparison.not_assigned)
        if body.index >= len(waiting):
            raise ApiError(404, "index_not_found", "There is no such sentence")
        reply_line = waiting.pop(body.index)
        lines = list(comparison.lines)
        if not body.ignore:
            if body.po_id is None or body.line_no is None:
                raise ApiError(422, "line_missing", "Name an order line, or ignore the sentence")
            schedules = _schedules(record, body.po_id, body.line_no)
            for i, line in enumerate(lines):
                if (line.po_id, line.line_no) == (body.po_id, body.line_no):
                    lines[i] = assign_line(schedules, line, reply_line)

        # The numbers of the sentences behind it move up by one.
        rest = [c for c in record["candidates"] if c["index"] != body.index]
        record["candidates"] = [{**c, "index": i} for i, c in enumerate(rest)]
        update = {"lines": tuple(lines), "not_assigned": tuple(waiting)}
        _save(request, store, record, comparison.model_copy(update=update))
        return _answer(record)


@router.post("/replies/{reply_id}/lines")
def correct(reply_id: str, body: LineBody, request: Request, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _load_open(store, reply_id)
        schedules = _schedules(record, body.po_id, body.line_no)
        if not body.deliveries and body.unit_price is None:
            raise ApiError(422, "nothing_entered", "Enter a delivery or a price")
        if any(d.promised_date is None for d in body.deliveries):
            raise ApiError(422, "date_missing", "Every delivery needs a date")
        several = len(body.deliveries) > 1 or len(schedules) > 1
        if several and any(d.quantity is None for d in body.deliveries):
            raise ApiError(422, "quantity_missing", "Several deliveries need their quantities")
        comparison = ReplyComparison.model_validate(record["comparison"])
        lines = list(comparison.lines)
        for i, line in enumerate(lines):
            if (line.po_id, line.line_no) == (body.po_id, body.line_no):
                lines[i] = correct_line(
                    schedules,
                    line,
                    body.deliveries,
                    body.unit_price,
                    body.by or record.get("decided_by") or "BUYER",
                )
        _save(request, store, record, comparison.model_copy(update={"lines": tuple(lines)}))
        return _answer(record)


@router.post("/replies/{reply_id}/confirm")
def confirm(reply_id: str, body: ConfirmBody, request: Request, store: Store) -> dict[str, Any]:
    """The suggested deliveries are right, and their days are arrival days."""
    with store.lock:
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])
        lines = {(line.po_id, line.line_no): line for line in comparison.lines}
        for one in body.lines:
            key = (one.po_id, one.line_no)
            schedules = _schedules(record, *key)
            if key not in lines:
                raise ApiError(404, "line_not_found", "This supplier has no such open order line")
            suggested = list(lines[key].suggested)
            if not suggested:
                raise ApiError(409, "nothing_suggested", "Nothing is suggested for this line")
            lines[key] = correct_line(schedules, lines[key], suggested, None)
        update = {"lines": tuple(lines.values())}
        _save(request, store, record, comparison.model_copy(update=update))
        return _answer(record)


@router.post("/replies/{reply_id}/sentences")
def decide_sentence(
    reply_id: str, body: SentenceBody, request: Request, store: Store
) -> dict[str, Any]:
    with store.lock:
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])
        sentences = list(comparison.other_sentences)
        if body.index >= len(sentences):
            raise ApiError(404, "index_not_found", "There is no such sentence")
        decided = sentences[body.index].model_copy(update={"decision": body.decision})
        sentences[body.index] = decided
        update = {"other_sentences": tuple(sentences)}
        _save(request, store, record, comparison.model_copy(update=update))
        return _answer(record)


@router.post("/replies/{reply_id}/answer")
def answer_question(reply_id: str, body: AnswerBody, request: Request, store: Store) -> ChaseList:
    """What material control thinks of a change. The decision of the buyer stays open."""
    with store.lock:
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])
        answer = InternalAnswer(acceptable=body.acceptable, note=body.note, answered_by=body.by)
        asked = False
        lines = []
        for line in comparison.lines:
            differences = []
            for d in line.differences:
                key = (line.po_id, line.line_no, d.field)
                meant = key == (body.po_id, body.line_no, body.field)
                if meant and d.decision is Decision.ASK_INTERNAL:
                    asked = True
                    d = d.model_copy(update={"internal_answer": answer})
                differences.append(d)
            lines.append(line.model_copy(update={"differences": tuple(differences)}))
        if not asked:
            raise ApiError(409, "not_asked", "The buyer did not ask about this difference")
        _save(request, store, record, comparison.model_copy(update={"lines": tuple(lines)}))
        return chase_list(store)  # material control works on this page


@router.post("/replies/{reply_id}/decisions")
def decide(reply_id: str, body: DecisionsBody, request: Request, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])
        lines = {(line.po_id, line.line_no): line for line in comparison.lines}
        for one in body.decisions:
            key = (one.po_id, one.line_no)
            line = lines.get(key)
            if line is None:
                raise ApiError(404, "line_not_found", "This supplier has no such open order line")
            has_field = any(d.field is one.field for d in line.differences)
            if (
                one.field is DifferenceField.PRICE
                and not has_field
                and price_open(line, comparison)
            ):
                # There is no certain value to accept or refuse; the supplier can be asked.
                if one.decision not in (Decision.ASK_BACK, None):
                    raise ApiError(409, "price_not_known", "Enter the price first")
                asked = [k for k in record.get("price_asked", []) if k != f"{key[0]}|{key[1]}"]
                if one.decision is Decision.ASK_BACK:
                    asked.append(f"{key[0]}|{key[1]}")
                record["price_asked"] = asked
                continue
            if not has_field:
                raise ApiError(404, "difference_not_found", "This line has no such difference")
            differences = []
            for d in line.differences:
                if d.field is one.field:
                    update: dict[str, Any] = {"decision": one.decision}
                    asked_again = one.decision is Decision.ASK_INTERNAL
                    if asked_again and d.decision is not Decision.ASK_INTERNAL:
                        update["internal_answer"] = None
                    d = d.model_copy(update=update)
                differences.append(d)
            lines[key] = line.model_copy(update={"differences": tuple(differences)})
            decided = f"{one.po_id}|{one.line_no}"
            about_price = one.field in (DifferenceField.PRICE, DifferenceField.CURRENCY)
            if not about_price and decided not in record["decided_now"]:
                record["decided_now"].append(decided)
        record["decided_by"] = body.by
        _save(
            request, store, record, comparison.model_copy(update={"lines": tuple(lines.values())})
        )
        return _answer(record)


def _questions(record: dict[str, Any], comparison: ReplyComparison) -> list[Question]:
    """What the letter says about each line; with nothing but order data and the values that the
    supplier named."""
    out = []
    for line in comparison.lines:
        schedules = tuple(_schedules(record, line.po_id, line.line_no))
        by_decision: dict[Decision | None, list[Difference]] = {}
        for d in line.differences:
            by_decision.setdefault(d.decision, []).append(d)
        answers = (
            Decision.ACCEPT,
            Decision.REFUSE,
            Decision.ASK_INTERNAL,
            Decision.NOT_THIS_ORDER,
        )
        for decision in answers:
            differences = by_decision.get(decision, [])
            if differences:
                question = Question(
                    schedules,
                    tuple(d.field for d in differences),
                    refused=decision is Decision.REFUSE,
                    agreed=decision is Decision.ACCEPT,
                    checking=decision is Decision.ASK_INTERNAL,
                    not_this_order=decision is Decision.NOT_THIS_ORDER,
                    named=tuple((d.field, d.replied) for d in differences),
                )
                out.append(question)

        # A change that stands clearly in the message: what else can be done?
        asked_back = by_decision.get(Decision.ASK_BACK, [])
        if asked_back:
            question = Question(
                schedules,
                tuple(d.field for d in asked_back),
                named=tuple((d.field, d.replied) for d in asked_back),
                certain=True,
                later=_is_later(schedules, line, asked_back),
            )
            out.append(question)

        # What the supplier has to say more about: only what is open.
        asked = []
        named = []
        if is_open(line) and Topic.CANCEL in line.topics:
            out.append(Question(schedules, (DifferenceField.DATE,), cancel=True))
        elif is_open(line):
            if Topic.PRICE in line.topics:
                asked.append(DifferenceField.PRICE)
                if line.suggested_price is not None:
                    named.append((DifferenceField.PRICE, show(line.suggested_price)))
            difficult = says_difficult(line)
            if difficult:
                asked.append(DifferenceField.DATE)
            elif set(line.topics) != {Topic.PRICE}:
                asked += [DifferenceField.DATE, DifferenceField.QUANTITY]
            days = [d.promised_date for d in line.suggested if d.promised_date is not None]
            if len(days) == 1:
                named.append((DifferenceField.DATE, str(days[0])))
            fields = tuple(dict.fromkeys(asked))
            out.append(Question(schedules, fields, named=tuple(named), difficult=difficult))
    return out


def _is_later(
    schedules: tuple[OpenPoLine, ...], line: LineResult, asked_back: list[Difference]
) -> bool:
    """A part or everything comes after the last ordered day."""
    if not any(d.field in (DifferenceField.DATE, DifferenceField.SPLIT) for d in asked_back):
        return False
    days = [d.promised_date for d in line.deliveries if d.promised_date is not None]
    return bool(days) and max(days) > max(s.due_date for s in schedules)


def _draft(
    record: dict[str, Any], comparison: ReplyComparison, language: Language
) -> SupplierDraft:
    named = [n.po_id for n in comparison.lines if n.status is not LineStatus.NOT_MENTIONED]
    codes = [s.code for s in comparison.other_sentences if s.decision == "ASK_BACK"]
    return build_draft(
        f"{record['reply_id']}-draft-{language}",
        record["supplier_id"],
        record["supplier_name"],
        language,
        _questions(record, comparison),
        bool(comparison.missing_attachments),
        tuple(dict.fromkeys(named)),
        tuple(codes),
    )


@router.get("/replies/{reply_id}/draft")
def draft(reply_id: str, store: Store, language: Language = "zh-TW") -> SupplierDraft:
    record = _load(store, reply_id)
    if record["supplier_id"] is None:
        raise ApiError(409, "supplier_missing", "Choose the supplier first")
    comparison = ReplyComparison.model_validate(record["comparison"])
    if record["status"] == "OPEN":
        # As `done` does it, so that the preview is the letter.
        lines = tuple(_confirmed_before(store, record, comparison.lines))
        comparison = comparison.model_copy(update={"lines": lines})
    return _draft(record, comparison, language)


@router.post("/replies/{reply_id}/done")
def done(reply_id: str, body: DoneBody, request: Request, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _load(store, reply_id)
        if record["status"] == "DONE" and record["result"] is not None:
            return dict(record["result"])  # pressed twice
        record = _load_open(store, reply_id)
        comparison = ReplyComparison.model_validate(record["comparison"])

        # 1. Everything must be decided first.
        if comparison.not_assigned:
            raise ApiError(409, "not_assigned_open", "Assign or ignore every sentence first")
        if any(d.decision is None for line in comparison.lines for d in line.differences):
            raise ApiError(409, "decision_missing", "Decide on every difference first")
        for line in comparison.lines:
            asked = f"{line.po_id}|{line.line_no}" in record.get("price_asked", [])
            if price_open(line, comparison) and not asked:
                raise ApiError(409, "price_undecided", "A price is named that is not certain")
        for sentence in comparison.other_sentences:
            if sentence.code in NEED_DECISION and sentence.decision is None:
                raise ApiError(409, "sentence_undecided", "Decide on every price or cancellation")
        # Another reply may have confirmed a line since this one was read.
        lines = tuple(_confirmed_before(store, record, comparison.lines))
        comparison = comparison.model_copy(update={"lines": lines})
        record["comparison"] = comparison.model_dump(mode="json")

        # 2. Accepted dates for flow A, and the table of changes for the ERP.
        snapshot = store.snapshot(store.days()[-1])
        erp_open = {(o.po_id, o.line_no, o.schedule_no): open_quantity(o) for o in snapshot.orders}
        new: list[PromisedDate] = []
        promised: dict[str, Any] = {}
        changes: list[dict[str, Any]] = []
        for line in comparison.lines:
            accepted = {d.field for d in line.differences if d.decision is Decision.ACCEPT}
            if not accepted:
                continue
            schedules = _schedules(record, line.po_id, line.line_no)
            entries = promises_for(
                schedules,
                line,
                accepted,
                snapshot.as_of,
                _newest(store),
                reply_id,
                body.by,
                lambda s: erp_open.get((s.po_id, s.line_no, s.schedule_no), open_quantity(s)),
            )
            key = f"{line.po_id}|{line.line_no}"
            told = [[p.schedule_no, str(p.promised_date), str(p.quantity)] for p in entries]
            if entries:
                new += entries
                promised[key] = told
            changes += _changes(schedules, line, entries, accepted)

        # 3. The report; the reply waits while a question is open.
        record["lines_answered_by"] = None
        waiting_for = _waiting_for({**record, "status": "WAITING"}, comparison)
        decisions = {d.decision for line in comparison.lines for d in line.differences}
        waits = bool(waiting_for) or Decision.ASK_INTERNAL in decisions
        report = build_report(
            f"{reply_id}-report",
            # The day of the data; noon in UTC is the same day in Taiwan.
            datetime.combine(snapshot.as_of, time(12), UTC),
            body.by,
            snapshot.data_origin,
            record["supplier_name"],
            comparison,
        )
        # The letter says everything that is refused, asked, checked or not for this order.
        answer = None
        to_say = {Decision.REFUSE, Decision.ASK_INTERNAL, Decision.NOT_THIS_ORDER}
        if decisions & to_say or "SUPPLIER" in waiting_for or "ATTACHMENT" in waiting_for:
            answer = _draft(record, comparison, "zh-TW").model_dump(mode="json")
        result = {
            "report": report.model_dump(mode="json"),
            "draft": answer,
            "changes": changes,
        }
        record["status"] = "WAITING" if waits else "DONE"
        before = record["promised"]
        record["promised"] = promised
        record["result"] = result
        # Deciding again replaces what this reply gave before. Lines nobody decided on since the
        # last time keep their place in the history: a date told later by phone stays the newest.
        moved = set()
        for key in promised.keys() | before.keys():
            if (key in promised) != (key in before) or key in record["decided_now"]:
                po_id, line_no = key.rsplit("|", 1)
                moved.add((po_id, int(line_no)))
        record["decided_now"] = []
        if moved:
            changed = [p for p in new if (p.po_id, p.line_no) in moved]
            store.set_reply_promises(reply_id, moved, changed)
        store.write(f"replies/{reply_id}", record)
        _close_answered(store, record)
        return result


def _close_answered(store: FollowupStore, record: dict[str, Any]) -> None:
    """Closes older waiting replies when newer ones answered every line they waited for.

    A missing attachment or a general question stays: only a person knows whether it came. The
    reply then waits for this alone."""
    of_supplier = []
    for reply_id in store.names("replies"):
        other = store.read(f"replies/{reply_id}")
        if other["supplier_id"] == record["supplier_id"] and other["status"] != "OPEN":
            of_supplier.append(other)
    of_supplier.sort(key=lambda r: (r["received_on"], r["reply_id"]))
    still_open = set()
    for order in store.snapshot(store.days()[-1]).orders:
        if open_quantity(order) > 0:
            still_open.add((order.po_id, order.line_no))
    for i, older in enumerate(of_supplier):
        if older["status"] != "WAITING" or older.get("lines_answered_by"):
            continue
        comparison = ReplyComparison.model_validate(older["comparison"])
        # A date does not answer a question about the price, and the other way round.
        prices = {DifferenceField.PRICE, DifferenceField.CURRENCY}
        waits_for = set()
        for line in comparison.lines:
            key = (line.po_id, line.line_no)
            if key not in still_open:
                continue  # it came in the meantime
            if is_open(line):
                if Topic.PRICE in line.topics:
                    waits_for.add((*key, "PRICE"))
                if set(line.topics) != {Topic.PRICE}:
                    waits_for.add((*key, "DELIVERY"))
            for d in line.differences:
                if d.decision in (Decision.ASK_BACK, Decision.ASK_INTERNAL, Decision.REFUSE):
                    waits_for.add((*key, "PRICE" if d.field in prices else "DELIVERY"))
        closed_by = None
        for newer in of_supplier[i + 1 :]:
            for line in ReplyComparison.model_validate(newer["comparison"]).lines:
                if line.status not in (LineStatus.SAME, LineStatus.CHANGED):
                    continue
                key = (line.po_id, line.line_no)
                fields = {d.field for d in line.differences}
                answered = set()
                if fields & prices:
                    answered.add((*key, "PRICE"))
                # Of a line in doubt only the price may be open: then its date is an answer.
                date_clear = not line.unclear or set(line.topics) == {Topic.PRICE}
                says_day = fields - prices or line.deliveries or line.status is LineStatus.SAME
                if date_clear and says_day:
                    answered.add((*key, "DELIVERY"))
                if answered & waits_for:
                    waits_for -= answered
                    closed_by = newer["reply_id"]
        if closed_by and not waits_for:
            older["lines_answered_by"] = closed_by
            asked_generally = any(s.decision == "ASK_BACK" for s in comparison.other_sentences)
            if not comparison.missing_attachments and not asked_generally:
                older["status"] = "DONE"
                older["closed_by"] = closed_by
            store.write(f"replies/{older['reply_id']}", older)


def _changes(
    schedules: list[OpenPoLine],
    line: LineResult,
    entries: list[PromisedDate],
    accepted: set[DifferenceField],
) -> list[dict[str, Any]]:
    """Rows to type into the ERP."""
    by_number = {s.schedule_no: s for s in schedules}
    rows: list[tuple[int, str, str, str]] = []
    split = DifferenceField.SPLIT in accepted
    if split:
        next_number = max(by_number) + 1
        used = set()
        for p in entries:
            s = by_number[p.schedule_no]
            number, day, open_now = p.schedule_no, str(s.due_date), show(open_quantity(s))
            if number in used:  # a further delivery is a new schedule of the order line
                number, day, open_now = next_number, "", "0"
                next_number += 1
            used.add(p.schedule_no)
            rows.append((number, "DATE", day, str(p.promised_date)))
            rows.append((number, "QUANTITY", open_now, show(p.quantity or Decimal(0))))
    for d in line.differences:
        in_split = split and d.field in (DifferenceField.SPLIT, DifferenceField.QUANTITY)
        if d.field in accepted and not in_split:
            rows.append((schedules[0].schedule_no, d.field.value, d.ordered, d.replied))
    out = []
    for schedule_no, field, before, after in rows:
        if before == after:
            continue
        out.append(
            {
                "po_id": line.po_id,
                "line_no": line.line_no,
                "schedule_no": schedule_no,
                "material_id": line.material_id,
                "field": field,
                "before": before,
                "after": after,
            }
        )
    return out


@router.post("/replies/{reply_id}/close")
def close(reply_id: str, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _load(store, reply_id)
        if record["status"] != "WAITING" and record["supplier_id"] is not None:
            raise ApiError(409, "reply_not_waiting", "Only a waiting reply is closed by hand")
        record["status"] = "DONE"
        store.write(f"replies/{reply_id}", record)
        return _answer(record)


@router.post("/replies/{reply_id}/reopen")
def reopen(reply_id: str, store: Store) -> dict[str, Any]:
    """A finished reply can be decided again. The accepted dates stay until the next `done`."""
    with store.lock:
        record = _load(store, reply_id)
        if record["status"] != "DONE":
            raise ApiError(409, "reply_not_done", "Only a finished reply is opened again")
        record["status"] = "OPEN"
        record["closed_by"] = None
        record["lines_answered_by"] = None
        store.write(f"replies/{reply_id}", record)
        return _answer(record)


@router.get("/replies/{reply_id}/report")
def report(reply_id: str, store: Store) -> InternalReport:
    record = _load(store, reply_id)
    if record["result"] is None:
        raise ApiError(409, "not_done", "The report is written when the reply is done")
    return InternalReport.model_validate(record["result"]["report"])


@router.get("/replies/{reply_id}/result")
def result(reply_id: str, store: Store) -> dict[str, Any]:
    record = _load(store, reply_id)
    if record["result"] is None:
        raise ApiError(409, "not_done", "The result is there when the reply is done")
    return dict(record["result"])
