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
  index_not_found         404  no such sentence in `not_assigned`
  line_missing            422  neither an order line nor "ignore" was given
  nothing_entered         422  a correction without delivery and price
  date_missing            422  a delivery without a date
  quantity_missing        422  several deliveries, and one has no quantity
  difference_not_found    404  the line has no such difference
  not_assigned_open       409  sentences wait to be assigned or ignored
  decision_missing        409  a difference has no decision
  not_done                409  report and result exist after "done"
Codes of all routes: header_missing, origin_not_allowed (403), validation_error (422).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from followup_contracts import (
    Decision,
    Delivery,
    Difference,
    DifferenceField,
    InternalReport,
    LineResult,
    LineStatus,
    MessageWarning,
    OpenPoLine,
    PromisedDate,
    PromiseSource,
    ReplyComparison,
    SupplierDraft,
)
from followup_contracts.erp import Price, Text
from order_followup.chase.calculate import promise_groups, receipts_of
from order_followup.replies import (
    Question,
    assign_line,
    build_draft,
    build_report,
    compare_message,
    correct_line,
    is_open,
    open_quantity,
    plan,
    promises_for,
    read_message,
    show,
)
from pydantic import BaseModel, ConfigDict, Field

from msa_backend.errors import ApiError
from msa_backend.followup.app import store_of
from msa_backend.followup.chase_routes import chase_list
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
    return {key: record[key] for key in keys}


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
    lines = []
    for line in comparison.lines:
        line = _against_accepted_split(store, record, line)
        stop = None
        fields = {d.field for d in line.differences}
        if stop_date is not None and fields:
            schedules = _schedules(record, line.po_id, line.line_no)
            as_of = store.days()[-1]
            newest = _newest(store)
            extra = promises_for(schedules, line, fields, as_of, newest, record["reply_id"])
            stop = stop_date(line.material_id, extra)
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
    known: list[tuple[date, Decimal]] = []
    is_split = False
    for order in snapshot.orders:
        if (order.po_id, order.line_no) != (line.po_id, line.line_no):
            continue
        own = [p for p in history if p.schedule_no == order.schedule_no]
        groups = promise_groups(own)
        if groups and len(groups[-1]) > 1 and groups[-1][-1].reply_id is not None:
            is_split = True
        for receipt in receipts_of(order, own, snapshot.as_of, store.settings()):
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
        decision = None
        for d in line.differences:
            if d.field is DifferenceField.SPLIT and (d.ordered, d.replied) == (ordered, replied):
                decision = d.decision  # worked out before
        differences.insert(
            0,
            Difference(
                field=DifferenceField.SPLIT,
                ordered=ordered,
                replied=replied,
                quote=line.quote or "-",
                decision=decision,
            ),
        )
    status = LineStatus.CHANGED if differences else LineStatus.SAME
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
        understood = [s for s in comparison.other_sentences if s.code != "NOT_READ"]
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
        stops = [line.stop_date for line in comparison.lines if line.stop_date is not None]
        out.append(
            {
                "reply_id": reply_id,
                "supplier_name": record["supplier_name"],
                "received_on": record["received_on"],
                "status": record["status"],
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
                lines[i] = correct_line(schedules, line, body.deliveries, body.unit_price)
        _save(request, store, record, comparison.model_copy(update={"lines": tuple(lines)}))
        return _answer(record)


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
            if not any(d.field is one.field for d in line.differences):
                raise ApiError(404, "difference_not_found", "This line has no such difference")
            differences = []
            for d in line.differences:
                if d.field is one.field:
                    d = d.model_copy(update={"decision": one.decision})
                differences.append(d)
            lines[key] = line.model_copy(update={"differences": tuple(differences)})
        record["decided_by"] = body.by
        _save(
            request, store, record, comparison.model_copy(update={"lines": tuple(lines.values())})
        )
        return _answer(record)


def _questions(record: dict[str, Any], comparison: ReplyComparison) -> list[Question]:
    """Refused, asked back, not mentioned or not clear; with nothing but order data."""
    out = []
    for line in comparison.lines:
        schedules = tuple(_schedules(record, line.po_id, line.line_no))
        refused = tuple(d.field for d in line.differences if d.decision is Decision.REFUSE)
        asked = tuple(d.field for d in line.differences if d.decision is Decision.ASK_BACK)
        if refused:
            out.append(Question(schedules, refused, refused=True))
        if is_open(line):
            asked = (DifferenceField.DATE, DifferenceField.QUANTITY, *asked)
        if asked:
            out.append(Question(schedules, tuple(dict.fromkeys(asked))))
    return out


def _draft(
    record: dict[str, Any], comparison: ReplyComparison, language: Language
) -> SupplierDraft:
    return build_draft(
        f"{record['reply_id']}-draft-{language}",
        record["supplier_id"],
        record["supplier_name"],
        language,
        _questions(record, comparison),
        bool(comparison.missing_attachments),
    )


@router.get("/replies/{reply_id}/draft")
def draft(reply_id: str, store: Store, language: Language = "zh-TW") -> SupplierDraft:
    record = _load(store, reply_id)
    if record["supplier_id"] is None:
        raise ApiError(409, "supplier_missing", "Choose the supplier first")
    return _draft(record, ReplyComparison.model_validate(record["comparison"]), language)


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

        # 2. Accepted dates for flow A, and the table of changes for the ERP.
        snapshot = store.snapshot(store.days()[-1])
        new: list[PromisedDate] = []
        promised: dict[str, Any] = {}
        changes: list[dict[str, Any]] = []
        for line in comparison.lines:
            accepted = {d.field for d in line.differences if d.decision is Decision.ACCEPT}
            if not accepted:
                continue
            schedules = _schedules(record, line.po_id, line.line_no)
            entries = promises_for(
                schedules, line, accepted, snapshot.as_of, _newest(store), reply_id, body.by
            )
            key = f"{line.po_id}|{line.line_no}"
            told = [[p.schedule_no, str(p.promised_date), str(p.quantity)] for p in entries]
            if entries:
                new += entries
                promised[key] = told
            changes += _changes(schedules, line, entries, accepted)

        # 3. The report; the reply waits while a question is open.
        questions = _questions(record, comparison)
        waits = any(not question.refused for question in questions)
        waits = waits or bool(comparison.missing_attachments)
        for line in comparison.lines:
            waits = waits or any(d.decision is Decision.ASK_INTERNAL for d in line.differences)
        report = build_report(
            f"{reply_id}-report",
            datetime.now(UTC),
            body.by,
            snapshot.data_origin,
            record["supplier_name"],
            comparison,
        )
        answer = None
        if questions or comparison.missing_attachments:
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
        # Deciding again replaces what this reply gave before; the same decisions change nothing.
        moved = set()
        for key in promised.keys() | before.keys():
            if promised.get(key) != before.get(key):
                po_id, line_no = key.rsplit("|", 1)
                moved.add((po_id, int(line_no)))
        if moved:
            changed = [p for p in new if (p.po_id, p.line_no) in moved]
            store.set_reply_promises(reply_id, moved, changed)
        store.write(f"replies/{reply_id}", record)
        return result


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
        for p in entries:
            s = by_number[p.schedule_no]
            quantity = show(p.quantity or Decimal(0))
            rows.append((p.schedule_no, "DATE", str(s.due_date), str(p.promised_date)))
            rows.append((p.schedule_no, "QUANTITY", show(open_quantity(s)), quantity))
    for d in line.differences:
        in_split = split and d.field in (DifferenceField.SPLIT, DifferenceField.QUANTITY)
        if d.field in accepted and not in_split:
            rows.append((schedules[0].schedule_no, d.field.value, d.ordered, d.replied))
    out = []
    for schedule_no, field, before, after in rows:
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
