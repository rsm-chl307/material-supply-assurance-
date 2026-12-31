"""From three tables to the snapshot of a morning. A row that cannot be used is never dropped
silently: it becomes a problem, and its material cannot be calculated that day."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import TypeAdapter, ValidationError

from domain_contracts.base import ContractModel
from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    ErpCode,
    ErpSnapshot,
    ImportProblem,
    OpenPoLine,
    Part,
    StockRow,
    WorkOrderNeed,
)
from order_followup.chase.fields import (
    FIELDS,
    KINDS,
    KNOWN_HEADERS,
    Kind,
    WarehouseUse,
    normal,
    propose_warehouse,
)
from order_followup.chase.table import ImportRefused, Table, parse_date, parse_number

_ERP_CODE: TypeAdapter[str] = TypeAdapter(ErpCode)
_SAME_UNIT = {"PC": "PCS", "PCE": "PCS", "KGS": "KG"}  # other spellings, never a conversion
_SAME_CURRENCY = {"NTD": "TWD", "NT$": "TWD", "NT": "TWD", "RMB": "CNY"}


class RowProblem(ContractModel):
    """A problem and the material it belongs to. If it blocks, the material is undetermined."""

    material_id: str | None = None
    blocks: bool
    problem: ImportProblem


@dataclass
class Row:
    number: int
    material_id: str
    values: dict[str, Any]
    sheet: str = ""  # only if the file has several


def with_sheet(text: str, sheet: str) -> str:
    return f"{text} [{sheet}]" if sheet else text


@dataclass
class FileRows:
    rows: list[Row] = field(default_factory=list)
    problems: list[RowProblem] = field(default_factory=list)


def propose_mapping(
    kind: Kind, columns: list[str], remembered: Mapping[str, Any] | None
) -> tuple[dict[str, str | None], list[ImportProblem]]:
    """The column of each field: as the user chose it last time, else by its name."""
    old_mapping: dict[str, str | None] = remembered["mapping"] if remembered else {}
    old_columns: list[str] = remembered["columns"] if remembered else []
    mapping: dict[str, str | None] = {f.name: None for f in FIELDS[kind]}
    problems: list[ImportProblem] = []
    for name, column in old_mapping.items():
        if name in mapping and column in columns:
            mapping[name] = column

    # Known names, the most certain first. A column the user left out last time stays out.
    found: list[tuple[int, int, str, str]] = []
    for index, column in enumerate(columns):
        for name, place in KNOWN_HEADERS[kind].get(normal(column), []):
            found.append((place, index, name, column))
    for _, _, name, column in sorted(found):
        if mapping[name] is None and column not in mapping.values() and column not in old_columns:
            mapping[name] = column

    # One column is lost and one is new: probably the same column under a new name.
    lost = [f.name for f in FIELDS[kind] if old_mapping.get(f.name) and mapping[f.name] is None]
    new = [c for c in columns if c not in old_columns and c not in mapping.values()]
    if len(lost) == 1 and len(new) == 1:
        mapping[lost[0]] = new[0]

    for f in FIELDS[kind]:
        before, now = old_mapping.get(f.name), mapping[f.name]
        if before and now and before != now:
            detail = f"{f.name}: {before} -> {now}"
            problems.append(
                ImportProblem(file=kind, row=None, code="COLUMN_RENAMED", detail=detail, used=True)
            )
        if now is None and (f.required or before):
            problems.append(
                ImportProblem(file=kind, row=None, code="COLUMN_MISSING", detail=f.name)
            )
    return mapping, problems


def check_mapping(kind: Kind, columns: list[str], mapping: Mapping[str, str | None]) -> None:
    names = {f.name for f in FIELDS[kind]}
    unknown = [n for n in mapping if n not in names]
    unknown += [c for c in mapping.values() if c is not None and c not in columns]
    if unknown:
        raise ImportRefused("mapping_unknown", "Unknown field or column", unknown)
    missing = [f.name for f in FIELDS[kind] if f.required and not mapping.get(f.name)]
    if missing:
        raise ImportRefused("mapping_incomplete", "A required field has no column", missing)
    used = [c for c in mapping.values() if c is not None]
    twice = sorted({c for c in used if used.count(c) > 1})
    if twice:
        raise ImportRefused("mapping_column_twice", "A column is used for two fields", twice)


def warehouse_names(table: Table, column: str | None) -> list[str]:
    if column is None:
        return []
    at = table.columns.index(column)
    return sorted({cells[at] for _, cells in table.rows if cells[at]})


def propose_warehouses(
    names: list[str], remembered: Mapping[str, WarehouseUse]
) -> dict[str, WarehouseUse | None]:
    return {name: remembered.get(name) or propose_warehouse(name) for name in names}


def read_rows(
    kind: Kind,
    table: Table,
    mapping: Mapping[str, str | None],
    warehouses: Mapping[str, WarehouseUse | None] | None = None,
) -> FileRows:
    """Convert every row, then look for duplicates. `mapping` has passed `check_mapping`."""
    out = FileRows()
    place: dict[str, int] = {}
    for name, column in mapping.items():
        if column is not None:
            place[name] = table.columns.index(column)

    def report(
        row: int, sheet: str, code: str, detail: str, material: str | None, used: bool = False
    ) -> None:
        detail = with_sheet(detail, sheet)
        problem = ImportProblem(file=kind, row=row, code=code, detail=detail, used=used)
        blocks = not used and material is not None
        out.problems.append(RowProblem(material_id=material, blocks=blocks, problem=problem))

    # 1,234 beside 1.234 in one column: is the point a decimal point?
    doubtful: set[str] = set()
    for f in FIELDS[kind]:
        if f.name in place and f.type in ("quantity", "price"):
            column_cells = [cells[place[f.name]] for _, cells in table.rows]
            commas = any(re.fullmatch(r"-?[0-9]{1,3}(,[0-9]{3})+-?", c) for c in column_cells)
            points = any(re.fullmatch(r"-?[0-9]{1,3}\.[0-9]{3}-?", c) for c in column_cells)
            if commas and points:
                doubtful.add(f.name)

    seen: dict[tuple[str, ...], str] = {}
    ignored: dict[str, tuple[int, str, str]] = {}  # row, sheet and unit
    for (number, cells), sheet in zip(table.rows, table.sheets, strict=True):
        text = {name: cells[index] for name, index in place.items()}

        # Whose row is it?
        material = unicodedata.normalize("NFKC", text["material_id"])
        if not material:
            is_total = any(
                re.match(r"(合計|小計|總計|合计|小计|总计|total\b)", c, re.IGNORECASE)
                for c in cells
            )
            code = "TOTAL_ROW" if is_total else "MISSING_VALUE"
            report(number, sheet, code, "material_id", None)
            continue
        try:
            _ERP_CODE.validate_python(material)
        except ValidationError:
            report(number, sheet, "BAD_ID", f"material_id: {material[:80]}", None)
            continue

        # The user decided that this warehouse does not count.
        warehouse = text.get("warehouse", "")
        if warehouse and warehouses and warehouses.get(warehouse) == "IGNORE":
            ignored.setdefault(material, (number, sheet, text["unit"].upper()))
            continue

        # The same row twice is probably an error of the export; it counts once.
        if tuple(cells) in seen:
            problem = ImportProblem(
                file=kind,
                row=number,
                code="DUPLICATE_ROW",
                detail=with_sheet(f"{material}: = {seen[tuple(cells)]}", sheet),
            )
            out.problems.append(RowProblem(material_id=material, blocks=False, problem=problem))
            continue
        seen[tuple(cells)] = with_sheet(str(number), sheet)

        # Convert each field; the first value that cannot be read makes the row unusable.
        values: dict[str, Any] = {}
        failed: tuple[str, str] | None = None
        for f in FIELDS[kind]:
            if f.name not in text:
                continue
            raw = text[f.name]
            value: Any = raw or None
            code = "BAD_NUMBER"
            if f.name in doubtful and re.fullmatch(r"-?[0-9]{1,3}\.[0-9]{3}-?", raw):
                detail = f"{material}: {f.name}: {raw}"
                report(number, sheet, "NUMBER_DOUBTFUL", detail, material, used=True)
            if not raw:
                if f.required or f.name == "warehouse":
                    failed = failed or ("MISSING_VALUE", f.name)
                continue
            if f.type == "date":
                value = parse_date(raw)
                code = "BAD_DATE"
            elif f.type == "quantity":
                value = parse_number(raw)
                if value is not None and value < 0 and kind != "stock":
                    value = None
            elif f.type == "whole":
                value = parse_number(raw)
                if value is not None:
                    value = int(value) if value == int(value) and value >= 1 else None
            elif f.type == "price":
                # A price does not change the chase list, so the row is still used.
                value = parse_number(raw)
                if value is None or value < 0 or (f.name == "price_per" and value == 0):
                    report(
                        number, sheet, "BAD_PRICE", f"{material}: {raw[:80]}", material, used=True
                    )
                    continue
            elif f.type == "currency":
                value = _SAME_CURRENCY.get(raw.upper(), raw.upper())
                if not re.fullmatch(r"[A-Z]{3}", value):
                    report(
                        number,
                        sheet,
                        "BAD_CURRENCY",
                        f"{material}: {raw[:80]}",
                        material,
                        used=True,
                    )
                    continue
            elif f.type == "unit":
                value = _SAME_UNIT.get(raw.upper(), raw.upper())
            elif f.type == "text":
                value = raw[:200]
            if value is None:
                failed = failed or (code, f"{f.name}: {raw[:80]}")
            values[f.name] = value
        if failed:
            report(number, sheet, failed[0], f"{material}: {failed[1]}", material)
            continue
        out.rows.append(Row(number, material, values, sheet))

    # Rows for the same thing that say different things: nobody knows which one is right.
    # Needs are added up: a work order can take a component twice, for two operations.
    keys: list[tuple[Any, ...]] = []
    groups: dict[tuple[Any, ...], list[Row]] = {}
    materials_of_line: dict[tuple[Any, ...], set[str]] = {}
    for place_in_file, row in enumerate(out.rows):
        v = row.values
        key: tuple[Any, ...]
        if kind == "needs":
            key = (place_in_file,)
        elif kind == "stock":
            key = (row.material_id, v.get("warehouse"), v.get("lot"), v.get("location"))
        elif "schedule_no" in place:
            key = (v["po_id"], v["line_no"], v.get("schedule_no", 1))
        else:
            key = (v["po_id"], v["line_no"], v["due_date"])
        keys.append(key)
        groups.setdefault(key, []).append(row)
        if kind == "orders":
            materials = materials_of_line.setdefault((v["po_id"], v["line_no"]), set())
            materials.add(row.material_id)
    good: list[Row] = []
    for row, key in zip(out.rows, keys, strict=True):
        line = (row.values.get("po_id"), row.values.get("line_no"))
        if len(groups[key]) > 1 or len(materials_of_line.get(line, ())) > 1:
            numbers = ", ".join(with_sheet(str(r.number), r.sheet) for r in groups[key])
            detail = f"{row.material_id}: {numbers}"
            report(row.number, row.sheet, "CONFLICTING_ROWS", detail, row.material_id)
        else:
            good.append(row)
    out.rows = good

    # Without a schedule column the deliveries of one order line are numbered as they come.
    # `keep_schedule_numbers` puts the numbers of the import before in their place.
    if kind == "orders" and "schedule_no" not in place:
        last: dict[tuple[str, int], int] = {}
        for row in out.rows:
            line = (row.values["po_id"], row.values["line_no"])
            last[line] = last.get(line, 0) + 1
            row.values["schedule_no"] = last[line]

    if kind == "stock":
        # Known to the ERP, but nothing of it lies in a warehouse that counts: usable stock 0.
        elsewhere = {r.material_id for r in out.rows}
        elsewhere |= {p.material_id for p in out.problems if p.blocks and p.material_id}
        for material, (number, sheet, unit) in ignored.items():
            if unit and material not in elsewhere:
                report(number, sheet, "ONLY_IN_IGNORED_WAREHOUSE", material, material, used=True)
                nothing = {"on_hand_qty": Decimal(0), "unit": _SAME_UNIT.get(unit, unit)}
                out.rows.append(Row(number, material, nothing, sheet))
        for row in out.rows:
            if row.values["on_hand_qty"] < 0:
                detail = f"{row.material_id}: {row.values['on_hand_qty']}"
                report(row.number, row.sheet, "NEGATIVE_STOCK", detail, row.material_id, used=True)
    return out


def make_snapshot(
    as_of: date,
    data_origin: DataOrigin,
    files: Mapping[Kind, FileRows],
    warehouses: Mapping[str, WarehouseUse],
) -> tuple[ErpSnapshot, list[RowProblem]]:
    problems = [problem for kind in KINDS for problem in files[kind].problems]

    # One material has one unit in all three files; there are no conversions.
    units: dict[str, dict[str, tuple[Kind, Row]]] = {}
    for kind in KINDS:
        for row in files[kind].rows:
            first = units.setdefault(row.material_id, {})
            first.setdefault(row.values["unit"], (kind, row))
    for material, first in units.items():
        if len(first) > 1:
            for unit, (kind, row) in first.items():
                detail = with_sheet(f"{material}: {unit}", row.sheet)
                problem = ImportProblem(
                    file=kind, row=row.number, code="DIFFERENT_UNITS", detail=detail
                )
                problems.append(RowProblem(material_id=material, blocks=True, problem=problem))

    needs: list[WorkOrderNeed] = []
    orders: list[OpenPoLine] = []
    names: dict[str, Part] = {}
    for kind in KINDS:
        for row in files[kind].rows:
            v = {name: value for name, value in row.values.items() if value is not None}
            name = v.pop("material_name", None)
            v.pop("item_no", None)
            try:
                if kind == "needs":
                    needs.append(WorkOrderNeed(**v))
                elif kind == "orders":
                    v.setdefault("supplier_name", v["supplier_id"])
                    orders.append(OpenPoLine(**v))
                if name and row.material_id not in names:
                    part = Part(material_id=row.material_id, name=name, unit=v["unit"])
                    names[row.material_id] = part
            except ValidationError as error:
                bad = str(error.errors()[0]["loc"][0])
                detail = with_sheet(f"{row.material_id}: {bad}", row.sheet)
                problem = ImportProblem(file=kind, row=row.number, code="BAD_VALUE", detail=detail)
                problems.append(
                    RowProblem(material_id=row.material_id, blocks=True, problem=problem)
                )

    # The warehouses of a material together. A material with an unusable stock row gets no stock.
    blocked = {p.material_id for p in problems if p.blocks and p.problem.file == "stock"}
    stock_rows: dict[str, list[Row]] = {}
    for row in files["stock"].rows:
        if row.material_id not in blocked:
            stock_rows.setdefault(row.material_id, []).append(row)
    stock: list[StockRow] = []
    for material, rows in stock_rows.items():
        usable = Decimal(0)
        inspection = Decimal(0)
        for row in rows:
            if warehouses.get(row.values.get("warehouse", "")) == "INSPECTION":
                inspection += row.values["on_hand_qty"]
            else:
                usable += row.values["on_hand_qty"]
            inspection += row.values.get("in_inspection_qty") or Decimal(0)
        try:
            stock.append(
                StockRow(
                    material_id=material,
                    on_hand_qty=usable,
                    in_inspection_qty=max(inspection, Decimal(0)),
                    unit=rows[0].values["unit"],
                )
            )
        except ValidationError:
            number = rows[0].number
            detail = with_sheet(material, rows[0].sheet)
            problem = ImportProblem(file="stock", row=number, code="BAD_VALUE", detail=detail)
            problems.append(RowProblem(material_id=material, blocks=True, problem=problem))

    snapshot = ErpSnapshot(
        as_of=as_of,
        data_origin=data_origin,
        needs=tuple(needs),
        orders=tuple(orders),
        stock=tuple(stock),
        parts=tuple(names.values()),
    )
    return snapshot, problems


def keep_schedule_numbers(
    snapshot: ErpSnapshot,
    before: Mapping[tuple[str, int], list[OpenPoLine]],
    highest: Mapping[tuple[str, int], int],
) -> tuple[ErpSnapshot, list[RowProblem]]:
    """Give each delivery the number it had, for an export without a schedule column.

    An accepted date hangs on this number. A wrong match would give it to another delivery, so
    what does not match for certain gets a new number, above `highest` ever used for the line.
    """
    problems: list[RowProblem] = []
    lines: dict[tuple[str, int], list[OpenPoLine]] = {}
    for order in snapshot.orders:
        lines.setdefault((order.po_id, order.line_no), []).append(order)

    orders: list[OpenPoLine] = []
    for line, deliveries in lines.items():
        old = sorted(before.get(line, []), key=lambda o: (o.due_date, o.schedule_no))
        new = sorted(deliveries, key=lambda o: o.due_date)
        numbers: dict[date, int] = {}  # by due date, which is unique within a line here

        # 1. Same date and same quantity.
        for n in new:
            for o in old:
                if (o.due_date, o.ordered_qty) == (n.due_date, n.ordered_qty):
                    numbers[n.due_date] = o.schedule_no
                    old.remove(o)
                    break
        new = [n for n in new if n.due_date not in numbers]

        # 2. Same quantity, if as many deliveries had it before as have it now.
        for quantity in sorted({n.ordered_qty for n in new}):
            old_same = [o for o in old if o.ordered_qty == quantity]
            new_same = [n for n in new if n.ordered_qty == quantity]
            if len(old_same) == len(new_same):
                for o, n in zip(old_same, new_same, strict=True):
                    numbers[n.due_date] = o.schedule_no
                    old.remove(o)
        new = [n for n in new if n.due_date not in numbers]

        # 3. What is left in its order, if the counts agree; else new numbers.
        if len(old) == len(new):
            for o, n in zip(old, new, strict=True):
                numbers[n.due_date] = o.schedule_no
        else:
            next_number = highest.get(line, 0) + 1
            for n in new:
                numbers[n.due_date] = next_number
                next_number += 1
                if old:
                    detail = f"{n.material_id}: {n.po_id}-{n.line_no} {n.due_date}"
                    problem = ImportProblem(
                        file="orders",
                        row=None,
                        code="DELIVERY_NOT_MATCHED",
                        detail=detail,
                        used=True,
                    )
                    problems.append(
                        RowProblem(material_id=n.material_id, blocks=False, problem=problem)
                    )
        for n in deliveries:
            orders.append(n.model_copy(update={"schedule_no": numbers[n.due_date]}))
    return snapshot.model_copy(update={"orders": tuple(orders)}), problems
