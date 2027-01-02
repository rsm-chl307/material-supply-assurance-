# ruff: noqa: RUF001
"""Mails of the test mailbox: read, sorted, compared, and the drafts that follow (ADR-076).

For every new mail the program works alone up to the point where a person has to decide:
the sender from the address book, the kind, the order lines (a reply as if pasted), and for each
attached specification a case of SpecGuard with material and product filled in. It sends nothing:
"send" writes the mail into the outbox of this computer after a person has pressed the button.

Error codes:
  mailbox_missing         409  no test mailbox is configured
  mail_not_found          404  no such mail
  mail_not_read           409  the mail has to be fetched first
  recipient_not_allowed   422  not in the address book, or of the wrong side
"""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from followup_contracts import ContactKind, ErpSnapshot, LineStatus
from order_followup.mail import (
    Mail,
    SpecItem,
    genre_of,
    materials_named,
    products_named,
    spec_drafts,
)
from order_followup.replies import NEED_DECISION, compare_message, open_quantity, read_message
from pydantic import BaseModel, ConfigDict, Field
from spec_compliance.assessment.review import cached_document

from msa_backend.errors import ApiError
from msa_backend.followup import reply_routes
from msa_backend.followup.app import store_of
from msa_backend.followup.chase_routes import Store, chase_list
from msa_backend.followup.mailbox import MAIL_ID, Mailbox
from msa_backend.followup.store import FollowupStore
from msa_backend.routers import spec_cases
from msa_backend.spec_cases import SUFFIXES, CaseStore
from msa_backend.spec_probe import read_safely

router = APIRouter()
AUTO = "系統自動帶入"
_FETCH = threading.Lock()  # one mail is read once

# Reasons of SpecGuard that mean: there is a value, but nobody promises it.
NO_GUARANTEE = {"POINT_IS_NOT_A_GUARANTEE", "TYPICAL_ONLY", "BASIS_NOT_DECLARED"}


class SendBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(max_length=80)
    audience: Literal["SUPPLIER", "INTERNAL"]
    to: list[str] = Field(min_length=1, max_length=20)  # contact ids
    cc: list[str] = Field(default=[], max_length=20)
    subject: str = Field(min_length=1, max_length=300, pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1, max_length=50_000)
    by: str = Field(min_length=1, max_length=100)


def spec_access(request: Request, _: Response) -> spec_cases.Configured:
    """SpecGuard inside this service: the cases of the mails, in the same folder as the rest."""
    store = store_of(request)
    register = request.app.state.spec_register
    if register is None:
        raise ApiError(503, "spec_review_disabled", "The SPEC review is not configured")
    return spec_cases.Configured(
        CaseStore(store.root / "spec"),
        register,
        four_eyes=False,
        base="/api/followup/spec",
        probe=lambda path: read_safely(path, register, 60, 60),  # the file comes from outside
    )


def _mailbox(request: Request) -> Mailbox:
    box: Mailbox | None = request.app.state.mailbox
    if box is None:
        raise ApiError(409, "mailbox_missing", "There is no test mailbox on this computer")
    return box


def _arrived(box: Mailbox, as_of: date | None) -> dict[str, Mail]:
    """The mails up to the day that is shown, newest first."""
    mails = {i: box.read(i) for i in box.ids()}
    known = {
        i: m
        for i, m in mails.items()
        if m.received_at is None or as_of is None or m.received_at.date() <= as_of
    }
    oldest = datetime.min.replace(tzinfo=UTC)
    return dict(sorted(known.items(), key=lambda x: x[1].received_at or oldest, reverse=True))


def _mail(request: Request, mail_id: str) -> Mail:
    box = _mailbox(request)
    if not MAIL_ID.fullmatch(mail_id) or mail_id not in box.ids():
        raise ApiError(404, "mail_not_found", "There is no such mail")
    return box.read(mail_id)


@router.post("/mail/fetch")
def fetch(request: Request, store: Store) -> dict[str, Any]:
    """Reads the next new mail, oldest first. The page repeats the call until none is left."""
    box = _mailbox(request)
    with _FETCH:
        days = store.days()
        arrived = _arrived(box, days[-1] if days else None)
        done = set(store.names("mail"))
        new = [i for i in reversed(arrived) if i not in done]
        if new:
            record = process(request, store, box, arrived[new[0]])
            store.write(f"mail/{new[0]}", record)
        return {"read": new[0] if new else None, "left": max(len(new) - 1, 0)}


def process(request: Request, store: FollowupStore, box: Mailbox, mail: Mail) -> dict[str, Any]:
    days = store.days()
    snapshot = store.snapshot(days[-1]) if days else None
    received = mail.received_at.date() if mail.received_at else days[-1] if days else date.today()
    text = f"{mail.subject}\n{mail.body}"
    contacts = box.contacts()

    # 1. The sender. Only the exact address counts; a new address of a known company is shown.
    contact = next((c for c in contacts if c.email.lower() == mail.sender), None)
    domain = mail.sender.rpartition("@")[2]
    similar = [c for c in contacts if c.email.lower().rpartition("@")[2] == domain]
    similar = [c for c in similar if c.kind is ContactKind.SUPPLIER]
    record: dict[str, Any] = {
        "received_on": received.isoformat(),
        "sender": "KNOWN" if contact else "NEW_ADDRESS" if similar else "UNKNOWN",
        "supplier_id": contact.supplier_id if contact else None,
        "similar_supplier_id": similar[0].supplier_id if similar and not contact else None,
        "kind": "OTHER",
        "reply_id": None,
        "specs": [],
        "warnings": [],
        "attachment_missing": False,
        "sent": [],
        "done_by": None,
    }
    supplier_id = record["supplier_id"]

    # 2. Each attached document that looks like a specification, also when a colleague passes it on.
    env = spec_access(request, Response())
    for attachment in mail.attachments:
        if not attachment.name.lower().endswith(SUFFIXES):
            record["specs"].append({"file": attachment.name, "problem": "NOT_READABLE"})
            continue
        record["specs"].append(
            _open_case(
                request, env, attachment.name, attachment.content, text, supplier_id, snapshot
            )
        )
    if contact is not None and contact.kind is ContactKind.INTERNAL:
        record["kind"] = "INTERNAL"
        return record

    # 3. What the words say about orders.
    orders = snapshot.orders if snapshot else ()
    own = [o for o in orders if o.supplier_id == supplier_id and open_quantity(o) > 0]
    parts = snapshot.parts if snapshot else ()
    names = tuple(a.name for a in mail.attachments)
    reading = read_message(mail.subject, mail.body, names, received, own, orders, parts)
    comparison, _ = compare_message("M-0", supplier_id or "UNKNOWN", own, reading)
    record["warnings"] = sorted({w.code for w in comparison.warnings})
    record["attachment_missing"] = bool(comparison.missing_attachments) and not mail.attachments

    spec_words = "SPECIFICATION_MESSAGE" in record["warnings"]
    has_spec = spec_words or any(s.get("case_id") for s in record["specs"])

    # 4. An order reply is stored like a pasted message. A specification that only names its order
    #    says nothing about the order itself.
    states = {line.status for line in comparison.lines}
    speaks = bool(states & {LineStatus.SAME, LineStatus.CHANGED})
    for statement in reading.statements:
        said = statement.reading
        speaks = speaks or bool(said.parts or said.mentioned or said.moves or said.says_price())
    if not has_spec:
        speaks = speaks or LineStatus.UNCLEAR in states or bool(comparison.not_assigned)
        speaks = speaks or any(s.code in NEED_DECISION for s in comparison.other_sentences)
    if speaks:
        record["reply_id"] = _add_reply(request, store, mail, supplier_id, received)
    record["kind"] = (
        "BOTH" if speaks and has_spec else "SPEC" if has_spec else "ORDER" if speaks else "OTHER"
    )
    return record


def _add_reply(
    request: Request, store: FollowupStore, mail: Mail, supplier_id: str | None, received: date
) -> str | None:
    """The mail as a reply, as if the buyer had pasted it. None: no orders are imported."""
    days = store.days()
    if not days:
        return None
    known = {o.supplier_id for o in store.snapshot(days[-1]).orders}
    message = reply_routes.MessageBody(
        subject=mail.subject,
        body=mail.body,
        received_on=received,
        supplier_id=supplier_id if supplier_id in known else None,
        attachments=[a.name for a in mail.attachments][:100],
    )
    reply_id: str = reply_routes.add_reply(message, request, store)["reply_id"]
    return reply_id


def _open_case(
    request: Request,
    env: spec_cases.Configured,
    name: str,
    content: bytes,
    text: str,
    supplier_id: str | None,
    snapshot: ErpSnapshot | None,
) -> dict[str, Any]:
    """A case of SpecGuard. Material and product are filled in only when one answer is possible."""
    out: dict[str, Any] = {
        "file": name,
        "case_id": None,
        "material_id": None,
        "suggested": None,
        "products": [],  # of the document, when it is not clear which one is meant
        "problem": None,
    }
    try:
        case = spec_cases.upload(env, content, name, AUTO)
    except ApiError as error:
        out["problem"] = error.code
        return out
    out["case_id"] = case["case_id"]
    path = env.store.source(case["case_id"], env.store.events(case["case_id"]))
    rows = [r.text for r in cached_document(path).rows]

    # The material: named in the mail, else of the order that is named, else in the document.
    links: dict[str, dict[str, str]] = request.app.state.material_specs["materials"]
    parts = snapshot.parts if snapshot else ()
    orders = snapshot.orders if snapshot else ()
    named = materials_named(f"{text}\n{name}", parts)
    if not named:
        named = [o.material_id for o in orders if o.po_id.upper() in text.upper()]
    if not named:
        named = materials_named("\n".join(rows[:12]), parts)
    named = list(dict.fromkeys(named))
    families = case["material_guess"]["proposed"]
    fitting = [m for m in named if m in links and links[m]["family"] in families]
    if not fitting and named and not any(m in links for m in named):
        out["material_id"] = named[0] if len(named) == 1 else None
        out["problem"] = "NO_LIMITS"
        return out
    if not fitting:
        # What this supplier may deliver, if that leaves one specification.
        approved = {
            s.material_id
            for s in (snapshot.suppliers if snapshot else ())
            if s.supplier_id == supplier_id
        }
        fitting = [m for m in sorted(approved) if m in links and links[m]["family"] in families]
    specs = {(links[m]["family"], links[m]["variant"]) for m in fitting}
    if len(fitting) == 1:
        out["material_id"] = fitting[0]

    own_numbers = [o.po_id for o in orders] + [p.material_id for p in parts]
    products = products_named(text, name, rows, own_numbers)
    out["products"] = products[:12] if len(products) > 1 else []
    genre = genre_of(name, rows)
    family, variant = next(iter(specs)) if len(specs) == 1 else ("", "")
    out["suggested"] = {
        "family": family or (families[0] if len(families) == 1 else ""),
        "variant": variant,
        "genre": genre or "",
        "product": products[0] if len(products) == 1 else "",
        "lot": None,
    }
    if not variant:
        out["problem"] = "CHOOSE_MATERIAL"
    elif len(products) != 1:
        out["problem"] = "CHOOSE_PRODUCT"
    elif genre is None:
        out["problem"] = "CHOOSE_GENRE"
    else:
        choice = spec_cases.MaterialIn(actor=AUTO, expected_seq=case["seq"], **out["suggested"])
        try:
            spec_cases.confirm_material(env, case["case_id"], choice)
        except ApiError as error:
            out["problem"] = error.code.upper()
    return out


def _spec_view(env: spec_cases.Configured, spec: dict[str, Any]) -> dict[str, Any]:
    """The stored entry with the present state of its case; a person may have worked on it."""
    view = {**spec, "status": None, "counts": {}, "choice": None, "signed_by": None}
    if spec.get("case_id") is None:
        return view
    case = spec_cases.get_case(env, spec["case_id"])
    outcomes = [f["outcome"] for f in case["findings"]]
    view["status"] = case["status"]
    view["choice"] = case["choice"]
    view["counts"] = {o: outcomes.count(o) for o in ("PASS", "FAIL", "NEEDS_REVIEW", "UNKNOWN")}
    view["signed_by"] = case["sign_off"]["actor"] if case["sign_off"] else None
    if case["choice"]:
        view["problem"] = None
    return view


def _row(
    request: Request, store: FollowupStore, mail_id: str, mail: Mail, record: dict[str, Any] | None
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "mail_id": mail_id,
        "sender_name": mail.sender_name,
        "sender": mail.sender,
        "subject": mail.subject,
        "received_at": mail.received_at,
        "attachments": [a.name for a in mail.attachments],
        "record": None,
        "next": "NEW",
    }
    if record is None:
        return row
    env = spec_access(request, Response())
    specs = [_spec_view(env, s) for s in record["specs"]]
    reply = store.read(f"replies/{record['reply_id']}") if record["reply_id"] else None
    row["record"] = {**record, "specs": specs, "reply_status": reply["status"] if reply else None}

    # The one thing a person does next with this mail.
    problems = {s["problem"] for s in specs}
    if record["done_by"]:
        row["next"] = "DONE"
    elif record["sender"] != "KNOWN":
        row["next"] = "CHECK_SENDER"
    elif problems & {"CHOOSE_MATERIAL", "CHOOSE_PRODUCT", "CHOOSE_GENRE", "PRODUCT_NOT_FOUND"}:
        row["next"] = "CHOOSE_MATERIAL"
    elif "NO_LIMITS" in problems:
        row["next"] = "NO_LIMITS"
    elif any(s["counts"].get("FAIL") for s in specs if not s["signed_by"]):
        row["next"] = "SPEC_DIFFERS"
    elif any(s["status"] == "IN_REVIEW" for s in specs):
        row["next"] = "CHECK_SPEC"
    elif record["attachment_missing"]:
        row["next"] = "ATTACHMENT_MISSING"
    elif reply and reply["status"] == "OPEN":
        row["next"] = "DECIDE_ORDER"
    else:
        row["next"] = "READ"
    return row


@router.get("/mail")
def list_mail(request: Request, store: Store) -> dict[str, Any]:
    if request.app.state.mailbox is None:
        return {"connected": False, "mails": []}
    days = store.days()
    rows = []
    for mail_id, mail in _arrived(_mailbox(request), days[-1] if days else None).items():
        rows.append(_row(request, store, mail_id, mail, store.read(f"mail/{mail_id}")))
    return {"connected": True, "mails": rows}


@router.get("/mail/outbox")
def outbox(store: Store) -> list[dict[str, Any]]:
    return [store.read(f"outbox/{name}") for name in reversed(store.names("outbox"))]


@router.get("/mail/{mail_id}")
def get_mail(mail_id: str, request: Request, store: Store) -> dict[str, Any]:
    mail = _mail(request, mail_id)
    row = _row(request, store, mail_id, mail, store.read(f"mail/{mail_id}"))
    contacts = [c.model_dump(mode="json") for c in _mailbox(request).contacts()]
    return {**row, "to": mail.to, "cc": mail.cc, "body": mail.body, "contacts": contacts}


def _record(store: FollowupStore, mail_id: str) -> dict[str, Any]:
    record: dict[str, Any] | None = store.read(f"mail/{mail_id}")
    if record is None:
        raise ApiError(409, "mail_not_read", "Fetch the mail first")
    return record


@router.get("/mail/{mail_id}/drafts")
def drafts(mail_id: str, request: Request, store: Store, ask: str = "") -> dict[str, Any]:
    """`ask`: items ("0:EN.DYI_DH,...") the person looked for in the document and did not find.

    An item the program did not find is not put into the draft by itself: it may only have been
    overlooked, and the supplier would be asked for something that is written there."""
    mail = _mail(request, mail_id)
    record = _record(store, mail_id)
    env = spec_access(request, Response())
    asked = {a for a in ask.split(",") if a}
    contacts = _mailbox(request).contacts()
    days = store.days()
    orders = store.snapshot(days[-1]).orders if days else ()
    parts = {p.material_id: p.name for p in store.snapshot(days[-1]).parts} if days else {}
    chase = chase_list(store) if days else None
    zh_names: dict[str, str] = request.app.state.material_specs["item_names_zh"]

    supplier_id = record["supplier_id"]
    own = [o for o in orders if o.supplier_id == supplier_id]
    sender = next((c for c in contacts if c.supplier_id and c.supplier_id == supplier_id), None)
    supplier_name = own[0].supplier_name if own else sender.name if sender else mail.sender_name
    # The language of the supplier's own words.
    chinese = any("\u4e00" <= c <= "\u9fff" for c in mail.subject + mail.body)

    out = []
    open_items = []
    jobs = [(n, s) for n, s in enumerate(record["specs"]) if s.get("case_id")]
    if not jobs and record["attachment_missing"]:
        jobs = [(0, {"file": None, "case_id": None, "material_id": None, "problem": None})]
    for n, spec in jobs:
        items: list[SpecItem] = []
        product = None
        if spec["case_id"]:
            case = spec_cases.get_case(env, spec["case_id"])
            product = case["choice"]["product"] if case["choice"] else None
            for f in case["findings"]:
                review = case["reviews"].get(f["ctq_id"], {})
                value = (f["extraction"] or {}).get("value")
                said = review.get("value")
                if said is None and value:
                    said = value.get("text") or limit_text(value, value["comparator"], f["unit"])
                name = zh_names.get(f["ctq_id"], f["name"]) if chinese else f["name"]
                need: Literal["DIFFERS", "GUARANTEE", "MISSING"] | None = None
                if f["outcome"] == "FAIL":
                    need = "DIFFERS"
                elif f["outcome"] != "PASS" and f["reason"] in NO_GUARANTEE:
                    need = "GUARANTEE"
                elif review.get("action") == "ASK_SUPPLIER" or f"{n}:{f['ctq_id']}" in asked:
                    need = "GUARANTEE" if said else "MISSING"
                elif f["outcome"] == "UNKNOWN":
                    open_items.append(
                        {"id": f"{n}:{f['ctq_id']}", "file": spec["file"], "name": name}
                    )
                if need:
                    limit = limit_text(f["requirement"], f["comparator"], f["unit"])
                    items.append(SpecItem(name, limit, said, need))
        material_id = spec["material_id"]
        stop = None
        if chase is not None and material_id:
            stop = next((i.stop_date for i in chase.items if i.material_id == material_id), None)
        built = spec_drafts(
            key=f"spec-{n}",
            subject=mail.subject,
            supplier_id=supplier_id,
            supplier_name=supplier_name,
            buyer=next((o.buyer for o in own if o.buyer), None),
            contacts=contacts,
            english=not chinese,
            file=spec["file"],
            product=product,
            material=parts.get(material_id, material_id) if material_id else None,
            items=items,
            attachment_missing=record["attachment_missing"] and n == jobs[0][0],
            limits_missing=spec["problem"] == "NO_LIMITS",
            stop_date=stop,
        )
        out += [vars(d) for d in built]
    return {"drafts": out, "not_found": open_items}


SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
UNITS = {"ohm*cm": "Ω·cm", "mohm": "mΩ", "degC": "°C", "%/degC": "%/°C", "um": "µm", "mm2": "mm²"}


def limit_text(v: dict[str, Any], comparator: str, unit: str) -> str:
    """A limit or a value as the page of SpecGuard writes it."""
    shown = {}
    for key, raw in v.items():
        text = str(raw)
        if isinstance(raw, str) and "E" in raw.upper() and raw[:1].isdigit():
            number, power = raw.upper().split("E")
            text = f"{number} × 10{power.lstrip('+').translate(SUPERSCRIPT)}"
        shown[key] = text
    end = f" {UNITS.get(unit, unit)}" if unit else ""
    if comparator == "MIN":
        return f"≥ {shown['lower']}{end}"
    if comparator == "POINT":
        return f"{shown['value']}{end}"
    if comparator == "MAX":
        return f"≤ {shown['upper']}{end}"
    if comparator == "RANGE":
        return f"{shown['lower']} – {shown['upper']}{end}"
    if comparator == "NOMINAL_TOL":
        plus = shown.get("tol_plus") or shown["tol"]
        minus = shown.get("tol_minus") or shown["tol"]
        around = f"± {plus}" if plus == minus else f"+{plus} / −{minus}"
        return f"{shown['nominal']} {around}{end}"
    return " / ".join(v.get("allowed") or [shown.get("text", "")])


@router.post("/mail/{mail_id}/send")
def send(mail_id: str, body: SendBody, request: Request, store: Store) -> dict[str, Any]:
    """Writes the mail into the outbox of this computer. There is no connection to a mail server."""
    mail = _mail(request, mail_id)
    contacts = {c.contact_id: c for c in _mailbox(request).contacts()}
    with store.lock:
        record = _record(store, mail_id)
        # An internal text never goes outside, and a supplier never gets the mail of another one.
        for contact_id in body.to + body.cc:
            contact = contacts.get(contact_id)
            allowed = contact is not None and (
                contact.kind is ContactKind.INTERNAL
                if body.audience == "INTERNAL"
                else contact.supplier_id is not None
                and contact.supplier_id == record["supplier_id"]
            )
            if not allowed:
                raise ApiError(422, "recipient_not_allowed", "This recipient is not allowed here")
        message = EmailMessage()
        message["From"] = "purchasing@factory.example"
        message["To"] = ", ".join(contacts[c].email for c in body.to)
        if body.cc:
            message["Cc"] = ", ".join(contacts[c].email for c in body.cc)
        message["Subject"] = body.subject
        now = datetime.now(UTC)
        message["Date"] = format_datetime(now)
        message["Message-ID"] = make_msgid(domain="factory.example")
        message.set_content(body.body)
        number = f"S-{len(store.names('outbox')) + 1:04d}"
        entry = {
            "sent_id": number,
            "mail_id": mail_id,
            "answers": mail.subject,
            "sent_at": now.isoformat(),
            **body.model_dump(),
            "to": [contacts[c].name for c in body.to],
            "cc": [contacts[c].name for c in body.cc],
        }
        store.write(f"outbox/{number}", entry)
        (store.root / "outbox" / f"{number}.eml").write_bytes(message.as_bytes())
        record["sent"] = [*record["sent"], {"key": body.key, "sent_id": number}]
        store.write(f"mail/{mail_id}", record)
    return entry


@router.post("/mail/{mail_id}/order")
def also_about_orders(mail_id: str, request: Request, store: Store) -> dict[str, Any]:
    """A person sees that the mail also speaks of an order, and the program did not."""
    mail = _mail(request, mail_id)
    with store.lock:
        record = _record(store, mail_id)
        if record["reply_id"] is None:
            received = date.fromisoformat(record["received_on"])
            supplier_id = record["supplier_id"]
            record["reply_id"] = _add_reply(request, store, mail, supplier_id, received)
            record["kind"] = "BOTH" if record["kind"] in ("SPEC", "BOTH") else "ORDER"
            store.write(f"mail/{mail_id}", record)
    return get_mail(mail_id, request, store)


class DoneMail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    by: str | None = Field(default=None, min_length=1, max_length=100)  # None: open it again


@router.post("/mail/{mail_id}/done")
def done(mail_id: str, body: DoneMail, request: Request, store: Store) -> dict[str, Any]:
    with store.lock:
        record = _record(store, mail_id)
        record["done_by"] = body.by
        store.write(f"mail/{mail_id}", record)
    return get_mail(mail_id, request, store)
