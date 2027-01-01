"""Import of the three exports and the chase list (flow A, docs/architecture/FOLLOWUP_API.md)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from followup_contracts import (
    ChaseList,
    ChaseSettings,
    ChaseState,
    EnteredDate,
    ErpCode,
    ErpSnapshot,
    ImportProblem,
    ManualCount,
    OpenPoLine,
    PromisedDate,
    PromiseSource,
    SourceFile,
)
from order_followup.chase.actions import with_actions
from order_followup.chase.calculate import DayData, build_list, promise_groups, stop_date
from order_followup.chase.export import to_csv, to_xlsx
from order_followup.chase.fields import FIELDS, KINDS, Kind, WarehouseUse
from order_followup.chase.importer import (
    FileRows,
    RowProblem,
    check_mapping,
    keep_schedule_numbers,
    make_snapshot,
    propose_mapping,
    propose_warehouses,
    read_rows,
    warehouse_names,
)
from order_followup.chase.table import MAX_BYTES, TAIPEI, ImportRefused, Table, read_table
from pydantic import BaseModel, ConfigDict, Field

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.followup.app import store_of
from msa_backend.followup.questions import internal_questions
from msa_backend.followup.store import FollowupStore

router = APIRouter()
Store = Annotated[FollowupStore, Depends(store_of)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldColumn(_Body):
    name: str
    required: bool
    column: str | None


class ImportPreview(_Body):
    kind: Kind
    name: str
    columns: list[str]
    sample: list[list[str]]
    fields: list[FieldColumn]
    warehouses: dict[str, WarehouseUse | None]  # None: the user must decide
    rows: int
    exported_at: datetime | None
    problems: list[ImportProblem]


class CommitFile(_Body):
    mapping: dict[str, str | None]
    exported_at: datetime | None = None
    warehouses: dict[str, WarehouseUse | None] | None = None
    confirm_empty: bool = False  # orders only: there really is no open order


class CommitBody(_Body):
    as_of: date
    files: dict[Kind, CommitFile]


class CountBody(_Body):
    material_id: ErpCode
    counted_qty: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    counted_by: str = Field(min_length=1, max_length=200)


class RestDate(_Body):
    promised_date: date


class PromiseBody(_Body):
    po_id: ErpCode
    line_no: int = Field(ge=1)
    schedule_no: int = Field(default=1, ge=1)
    promised_date: date
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    # What happens to the rest if the quantity is smaller than the open one.
    rest: Literal["ERP_DATE", "UNKNOWN"] | RestDate | None = None
    by: str = Field(min_length=1, max_length=200)


# Reading the store


def undated_of(
    store: FollowupStore, promises: list[PromisedDate]
) -> dict[tuple[str, int, int], Decimal]:
    """How much of each delivery had no date when a person entered dates for a part of it."""
    history: dict[tuple[str, int, int], list[PromisedDate]] = {}
    for p in promises:
        history.setdefault((p.po_id, p.line_no, p.schedule_no), []).append(p)
    dated: dict[date, dict[tuple[str, int, int], Decimal]] = {}
    for key, entries in history.items():
        newest = promise_groups(entries)[-1]
        quantities = [p.quantity for p in newest if p.quantity is not None]
        if newest[-1].source is not PromiseSource.ERP_EXPORT and quantities:
            dated.setdefault(newest[-1].known_on, {})[key] = sum(quantities, Decimal(0))
    undated: dict[tuple[str, int, int], Decimal] = {}
    for known_on, parts in dated.items():
        if known_on not in store.days():
            continue
        for o in store.snapshot(known_on).orders:
            key = (o.po_id, o.line_no, o.schedule_no)
            if key in parts:
                undated[key] = max(o.ordered_qty - o.received_qty - parts[key], Decimal(0))
    return undated


def day_data(store: FollowupStore, day: date, extra: list[PromisedDate] | None = None) -> DayData:
    """What was known on that day. The latest day also knows everything entered since."""
    later = [d for d in store.days() if d > day]
    promises = sorted([*store.promises(), *(extra or [])], key=lambda p: p.known_on)
    if later:
        promises = [p for p in promises if p.known_on < later[0]]
        counts = [ManualCount.model_validate(c) for c in store.read(f"past_counts/{day}", [])]
        old_counts = [
            ManualCount.model_validate(c) for c in store.read(f"past_old_counts/{day}", [])
        ]
    else:
        counts = store.counts()
        old_counts = store.old_counts()

    problems = store.read(f"imports/{day}", [])
    return DayData(
        snapshot=store.snapshot(day),
        files=store.files(day),
        problems=[RowProblem.model_validate(p) for p in problems],
        promises=promises,
        counts=counts,
        old_counts=old_counts,
        undated=undated_of(store, promises),
    )


def chase_list(store: FollowupStore, day: date | None = None) -> ChaseList:
    with store.lock:
        days = store.days()
        if not days:
            raise ApiError(404, "nothing_imported", "No export has been imported yet")
        day = day or days[-1]
        if day not in days:
            raise ApiError(404, "day_unknown", "Nothing was imported for this day")
        before = [d for d in days if d < day]
        previous = day_data(store, before[-1]) if before else None
        data = day_data(store, day)
        chase = build_list(data, previous, store.settings(), days[0])
        chase = with_actions(chase, data)
        if day == days[-1]:
            questions = tuple(internal_questions(store))
            entered = tuple(entered_dates(store))
            chase = chase.model_copy(update={"questions": questions, "entered_dates": entered})
        # The history keeps what the list of a day showed last.
        if day == days[-1] or str(day) not in store.read("summaries", {}):
            summaries = store.read("summaries", {})
            summary = summary_of(chase)
            if summaries.get(str(day)) != summary:
                store.write("summaries", {**summaries, str(day): summary})
        return chase


def entered_dates(store: FollowupStore) -> list[EnteredDate]:
    """The typed dates that count today, also for a material that is not on the list."""
    snapshot = store.snapshot(store.days()[-1])
    names = {p.material_id: p.name for p in snapshot.parts}
    history: dict[tuple[str, int, int], list[PromisedDate]] = {}
    for p in store.promises():
        history.setdefault((p.po_id, p.line_no, p.schedule_no), []).append(p)
    entered: list[EnteredDate] = []
    for o in snapshot.orders:
        entries = history.get((o.po_id, o.line_no, o.schedule_no), [])
        if not entries or o.received_qty >= o.ordered_qty:
            continue
        newest = promise_groups(entries)[-1]
        call_id = newest[0].reply_id
        if call_id is None or not call_id.startswith("T-"):
            continue
        entered.append(
            EnteredDate(
                call_id=call_id,
                po_id=o.po_id,
                line_no=o.line_no,
                schedule_no=o.schedule_no,
                material_id=o.material_id,
                material_name=names.get(o.material_id),
                parts=tuple(newest),
            )
        )
    return entered


def summary_of(chase: ChaseList) -> dict[str, int]:
    stops = [i for i in chase.items if i.state is not ChaseState.SOLVED]
    return {"stop_count": len(stops), "undetermined_count": len(chase.undetermined)}


def stop_date_with(
    store: FollowupStore, material_id: str, extra: list[PromisedDate]
) -> date | None:
    """The stop date as if these dates were accepted; nothing is stored."""
    with store.lock:
        days = store.days()
        if not days:
            return None
        return stop_date(day_data(store, days[-1], extra), store.settings(), material_id)


# Import


def preview_of(store: FollowupStore, kind: Kind, name: str, data: bytes) -> ImportPreview:
    remembered = store.read(f"mappings/{kind}")
    try:
        table = read_table(kind, data, remembered["columns"] if remembered else None)
    except ImportRefused as error:
        raise ApiError(422, error.code, error.message) from error
    mapping, problems = propose_mapping(kind, table.columns, remembered)
    problems += table.problems

    names = warehouse_names(table, mapping.get("warehouse"))
    warehouses = propose_warehouses(names, remembered["warehouses"] if remembered else {})
    for warehouse, use in warehouses.items():
        if use is None:
            problems.append(
                ImportProblem(file=kind, row=None, code="WAREHOUSE_UNKNOWN", detail=warehouse)
            )

    # A file that is cut off looks like good news, so the person is asked before computing.
    if store.days():
        for f in store.files(store.days()[-1]):
            if f.kind == kind and 2 * len(table.rows) < f.rows:
                detail = f"{f.rows} -> {len(table.rows)}"
                problems.append(
                    ImportProblem(
                        file=kind, row=None, code="FILE_INCOMPLETE", detail=detail, used=True
                    )
                )

    # With a complete mapping the preview already says which rows cannot be used.
    if all(mapping[f.name] for f in FIELDS[kind] if f.required):
        rows = read_rows(kind, table, mapping, warehouses)
        problems += [p.problem for p in rows.problems]
        if not rows.rows:
            problems.append(ImportProblem(file=kind, row=None, code="NO_ROWS"))
    return ImportPreview(
        kind=kind,
        name=name,
        columns=table.columns,
        sample=[cells for _, cells in table.rows[:5]],
        fields=[
            FieldColumn(name=f.name, required=f.required, column=mapping[f.name])
            for f in FIELDS[kind]
        ],
        warehouses=warehouses,
        rows=len(table.rows),
        exported_at=table.exported_at,
        problems=problems,
    )


def known_deliveries(
    store: FollowupStore, as_of: date, orders: tuple[OpenPoLine, ...]
) -> tuple[dict[tuple[str, int], list[OpenPoLine]], dict[tuple[str, int], int]]:
    """The deliveries of these order lines at the import before, and the highest number used."""
    highest: dict[tuple[str, int], int] = {}
    for p in store.promises():
        line = (p.po_id, p.line_no)
        highest[line] = max(highest.get(line, 0), p.schedule_no)

    # A line can be absent for a day, for example with an unreadable row: look further back.
    known: dict[tuple[str, int], list[OpenPoLine]] = {}
    wanted = {(o.po_id, o.line_no) for o in orders} & highest.keys()
    days = store.days()
    for day in reversed([d for d in days if d < as_of]):
        if not wanted:
            break
        for o in store.snapshot(day).orders:
            if (o.po_id, o.line_no) in wanted:
                known.setdefault((o.po_id, o.line_no), []).append(o)
        wanted -= known.keys()

    # The same day imported again keeps the numbers that it gave to new deliveries.
    if as_of in days:
        for o in store.snapshot(as_of).orders:
            deliveries = known.setdefault((o.po_id, o.line_no), [])
            if o.schedule_no not in [k.schedule_no for k in deliveries]:
                deliveries.append(o)
    return known, highest


@dataclass
class DaySource:
    """Where the rows of one kind come from."""

    name: str
    exported_at: datetime | None
    rows: int
    sha256: str


def commit_day(
    store: FollowupStore,
    body: CommitBody,
    uploads: Mapping[Kind, tuple[str, bytes]],
    origin: DataOrigin,
) -> ChaseList:
    """Everything is read and checked first; only then the day is written."""
    tables: dict[Kind, Table] = {}
    read: dict[Kind, FileRows] = {}
    warehouses: dict[str, WarehouseUse] = {}
    for kind in KINDS:
        remembered = store.read(f"mappings/{kind}")
        chosen = body.files[kind]
        try:
            columns = remembered["columns"] if remembered else None
            tables[kind] = read_table(kind, uploads[kind][1], columns)
            check_mapping(kind, tables[kind].columns, chosen.mapping)
        except ImportRefused as error:
            refused = ApiError(422, error.code, error.message)
            refused.details = [{"file": kind, "name": n} for n in error.names]
            raise refused from error
        if kind == "stock":
            names = warehouse_names(tables[kind], chosen.mapping.get("warehouse"))
            proposed = propose_warehouses(names, remembered["warehouses"] if remembered else {})
            undecided: list[str] = []
            for name in names:
                use = (chosen.warehouses or {}).get(name)
                if chosen.warehouses is None:
                    use = proposed[name]
                if use is None:
                    undecided.append(name)
                else:
                    warehouses[name] = use
            if undecided:
                refused = ApiError(422, "warehouses_undecided", "Say which warehouses count")
                refused.details = [{"file": kind, "name": n} for n in undecided]
                raise refused
        read[kind] = read_rows(kind, tables[kind], chosen.mapping, warehouses)
        # An empty file would give an empty list, which reads as "nothing is missing".
        if not read[kind].rows and not (kind == "orders" and chosen.confirm_empty):
            refused = ApiError(422, "no_rows", f"The {kind} file has no row that can be used")
            refused.details = [{"file": kind}]
            raise refused
    snapshot, problems = make_snapshot(body.as_of, origin, read, warehouses)
    for kind in KINDS:
        problems += [RowProblem(blocks=False, problem=p) for p in tables[kind].problems]

    with store.lock:
        if not body.files["orders"].mapping.get("schedule_no"):
            old_lines, highest = known_deliveries(store, body.as_of, snapshot.orders)
            snapshot, not_matched = keep_schedule_numbers(snapshot, old_lines, highest)
            problems += not_matched
        sources = {
            kind: DaySource(
                name=uploads[kind][0],
                exported_at=body.files[kind].exported_at,
                rows=len(tables[kind].rows),
                sha256=hashlib.sha256(uploads[kind][1]).hexdigest(),
            )
            for kind in KINDS
        }
        chase = save_day(store, snapshot, problems, sources)
        for kind in KINDS:
            old = store.read(f"mappings/{kind}")
            known = old["warehouses"] if old else {}
            store.write(
                f"mappings/{kind}",
                {
                    "columns": tables[kind].columns,
                    "mapping": body.files[kind].mapping,
                    "warehouses": {**known, **(warehouses if kind == "stock" else {})},
                },
            )
        return chase


def save_day(
    store: FollowupStore,
    snapshot: ErpSnapshot,
    problems: list[RowProblem],
    sources: Mapping[Kind, DaySource],
) -> ChaseList:
    """Writes a checked morning, from files or from the ERP pipeline."""
    as_of = snapshot.as_of
    with store.lock:
        days = store.days()
        before = [d for d in days if d < as_of]
        hashes = {kind: sources[kind].sha256 for kind in KINDS}
        hashes_before = store.read(f"hashes/{before[-1]}", {}) if before else {}
        rows_before = {f.kind: f.rows for f in store.files(before[-1])} if before else {}
        files: list[SourceFile] = []
        for kind in KINDS:
            exported_at = sources[kind].exported_at
            if exported_at is not None and exported_at.tzinfo is None:
                exported_at = exported_at.replace(tzinfo=TAIPEI)
            count, count_before = sources[kind].rows, rows_before.get(kind)
            files.append(
                SourceFile(
                    kind=kind,
                    name=sources[kind].name,
                    exported_at=exported_at,
                    rows=count,
                    rows_before=count_before,
                )
            )
            # An export of another day, or much shorter or longer than the last one, is doubtful.
            doubts: list[tuple[str, str]] = []
            if exported_at and exported_at.astimezone(TAIPEI).date() != as_of:
                doubts.append(("EXPORT_DAY_DIFFERS", exported_at.isoformat()))
            if count_before is not None and 2 * count < count_before:
                doubts.append(("FILE_INCOMPLETE", f"{count_before} -> {count}"))
            if count_before is not None and count > 2 * count_before:
                doubts.append(("ROWS_VERY_DIFFERENT", f"{count_before} -> {count}"))
            if hashes_before.get(kind) == hashes[kind]:
                doubts.append(("SAME_FILE_AS_BEFORE", f"{sources[kind].name}: {before[-1]}"))
            for code, detail in doubts:
                problem = ImportProblem(file=kind, row=None, code=code, detail=detail, used=True)
                problems.append(RowProblem(blocks=False, problem=problem))

        # A new day: the counts of the day before are now older than the export.
        if days and as_of > days[-1]:
            active = [c.model_dump(mode="json") for c in store.counts()]
            store.write(f"past_counts/{days[-1]}", active)
            undecided_then = [c.model_dump(mode="json") for c in store.old_counts()]
            store.write(f"past_old_counts/{days[-1]}", undecided_then)
            store.save_counts([])
            store.write("counts_decided", [])
        # An old count ends quietly if the export agrees; else it stays until somebody decides.
        # An older day that is imported later has no counts of its own and changes nothing here.
        if not days or as_of >= days[-1]:
            decided = store.read("counts_decided", [])
            stock = {s.material_id: s.on_hand_qty for s in snapshot.stock}
            open_counts: list[ManualCount] = []
            for day in reversed(before):
                if store.read(f"past_counts/{day}") is None:
                    continue
                for raw in store.read(f"past_counts/{day}") + store.read(
                    f"past_old_counts/{day}", []
                ):
                    counted = ManualCount.model_validate(raw)
                    if counted.material_id in decided:
                        continue
                    if stock.get(counted.material_id) != counted.counted_qty:
                        open_counts.append(counted)
                break
            store.save_old_counts(open_counts)

        # The problems first: without them a wrong row would look like a good one.
        store.write(f"imports/{as_of}", [p.model_dump(mode="json") for p in problems])
        store.save_snapshot(snapshot, files)
        store.write(f"hashes/{as_of}", hashes)
        chase_list(store, as_of)  # for the history
        # Like every other change this answers with the present list, also after an older day.
        return chase_list(store)


@router.post("/imports/commit")
def commit_import(body: CommitBody, store: Store) -> ChaseList:
    with store.lock:
        if store.read("demo"):
            # Example rows and real rows must never be in one history.
            raise ApiError(409, "demo_loaded", "Delete the example before you import your files")
        uploads: dict[Kind, tuple[str, bytes]] = {}
        for kind in KINDS:
            path = store.root / "uploads" / f"{kind}.bin"
            if kind not in body.files or not path.exists():
                raise ApiError(409, "file_missing", f"The {kind} file is missing")
            uploads[kind] = (store.read(f"uploads/{kind}")["name"], path.read_bytes())
        chase = commit_day(store, body, uploads, DataOrigin.UNVERIFIED)
        # Used once: tomorrow's import must not take a file of today by mistake.
        for kind in KINDS:
            (store.root / "uploads" / f"{kind}.bin").unlink()
        return chase


@router.post("/imports/{kind}")
async def preview_import(
    kind: Kind, request: Request, store: Store, filename: str = ""
) -> ImportPreview:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise ApiError(413, "file_too_large", "The file is larger than 10 MB")
    name = PurePosixPath(filename.replace("\\", "/")).name[:200] or kind
    preview = await run_in_threadpool(preview_of, store, kind, name, bytes(data))
    with store.lock:
        store.write(f"uploads/{kind}", {"name": name})
        (store.root / "uploads" / f"{kind}.bin").write_bytes(data)
    return preview


@router.delete("/imports/{kind}")
def remove_import(kind: Kind, store: Store) -> dict[str, list[str]]:
    """Take back a file that was given by mistake; answers with the files that are left."""
    with store.lock:
        (store.root / "uploads" / f"{kind}.bin").unlink(missing_ok=True)
        return {"kinds": [k for k in KINDS if (store.root / "uploads" / f"{k}.bin").exists()]}


# The list


@router.get("/chase")
def get_chase(store: Store, day: date | None = None) -> ChaseList:
    return chase_list(store, day)


@router.get("/chase/history")
def get_history(store: Store) -> list[dict[str, Any]]:
    with store.lock:
        days = store.days()
        if days:
            chase_list(store)  # today's numbers may have changed since the import
        summaries = store.read("summaries", {})
        return [{"as_of": str(d), **summaries[str(d)]} for d in days if str(d) in summaries]


@router.get("/chase/export")
def export_chase(store: Store, format: Literal["xlsx", "csv"] = "xlsx") -> Response:
    chase = chase_list(store)
    if format == "csv":
        content, media = to_csv(chase), "text/csv; charset=utf-8"
    else:
        content = to_xlsx(chase)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    name = f"chase-list-{chase.as_of}.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(content, media_type=media, headers=headers)


# What a person enters


@router.get("/counts")
def get_counts(store: Store) -> list[ManualCount]:
    return [*store.counts(), *store.old_counts()]


def decide_count(store: FollowupStore, material_id: str) -> None:
    """The older count of this material is settled, also if the same day is imported again."""
    store.save_old_counts([c for c in store.old_counts() if c.material_id != material_id])
    store.write("counts_decided", [*store.read("counts_decided", []), material_id])


@router.put("/counts")
def put_count(body: CountBody, store: Store) -> ChaseList:
    with store.lock:
        chase = chase_list(store)
        snapshot = store.snapshot(chase.as_of)
        known = {n.material_id for n in snapshot.needs}
        known |= {o.material_id for o in snapshot.orders}
        known |= {s.material_id for s in snapshot.stock}
        known |= {u.material_id for u in chase.undetermined}
        if body.material_id not in known:
            raise ApiError(404, "material_unknown", "The material is not in today's files")
        count = ManualCount(**body.model_dump(), counted_at=datetime.now(UTC))
        others = [c for c in store.counts() if c.material_id != body.material_id]
        store.save_counts([*others, count])
        decide_count(store, body.material_id)
        return chase_list(store)


@router.delete("/counts/{material_id:path}")
def delete_count(material_id: str, store: Store) -> ChaseList:
    with store.lock:
        store.save_counts([c for c in store.counts() if c.material_id != material_id])
        decide_count(store, material_id)
        return chase_list(store)


@router.post("/promises")
def post_promise(body: PromiseBody, store: Store) -> ChaseList:
    with store.lock:
        as_of = chase_list(store).as_of
        key = (body.po_id, body.line_no, body.schedule_no)
        order: OpenPoLine | None = None
        for o in store.snapshot(as_of).orders:
            if (o.po_id, o.line_no, o.schedule_no) == key:
                order = o
        if order is None:
            raise ApiError(404, "order_line_unknown", "This order line is not open")

        # A date for a part only: the person says what happens to the rest.
        parts: list[tuple[date, Decimal | None]] = [(body.promised_date, body.quantity)]
        remaining = Decimal(0)
        if body.quantity is not None:
            remaining = order.ordered_qty - order.received_qty - body.quantity
        if remaining > 0:
            if body.rest is None:
                missing = ApiError(422, "rest_missing", "Say what happens to the rest")
                missing.details = [{"remaining_qty": format(remaining, "f")}]
                raise missing
            if body.rest == "ERP_DATE":
                parts.append((order.due_date, remaining))
            elif isinstance(body.rest, RestDate):
                parts.append((body.rest.promised_date, remaining))
        given = [body.promised_date]
        if isinstance(body.rest, RestDate):
            given.append(body.rest.promised_date)
        if min(given) < as_of:
            raise ApiError(422, "date_in_the_past", "The promised date is before the list's day")
        if len(parts) == 2 and parts[0][0] == parts[1][0]:
            parts = [(body.promised_date, None)]  # both on one day: the whole open quantity

        # One call has one id, so that a later call replaces it as a whole. The id of a call that
        # was taken back is not used again.
        numbers = [store.read("last_call", 0)]
        for p in store.promises():
            if p.reply_id is not None and p.reply_id.startswith("T-"):
                numbers.append(int(p.reply_id[2:]))
        number = max(numbers) + 1
        store.write("last_call", number)
        call_id = f"T-{number:04d}"
        entries: list[PromisedDate] = []
        for promised_date, quantity in sorted(parts, key=lambda part: part[0]):
            entries.append(
                PromisedDate(
                    po_id=body.po_id,
                    line_no=body.line_no,
                    schedule_no=body.schedule_no,
                    known_on=as_of,
                    promised_date=promised_date,
                    quantity=quantity,
                    source=PromiseSource.MANUAL,
                    entered_by=body.by,
                    reply_id=call_id,
                )
            )
        store.add_promises(entries)
        return chase_list(store)


@router.delete("/promises/{call_id}")
def delete_promise(call_id: str, store: Store) -> ChaseList:
    """Take back what was typed in one call; what was known before counts again."""
    with store.lock:
        # A supplier's reply ("R-...") is decided on its own page.
        if not call_id.startswith("T-") or not store.remove_call(call_id):
            raise ApiError(404, "call_not_found", "There is no such typed date")
        return chase_list(store)


@router.get("/settings")
def get_settings(store: Store) -> ChaseSettings:
    return store.settings()


@router.put("/settings")
def put_settings(body: ChaseSettings, store: Store) -> ChaseList:
    with store.lock:
        store.save_settings(body)
        return chase_list(store)
