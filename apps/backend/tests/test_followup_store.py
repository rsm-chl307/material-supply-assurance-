"""The store and the door of the local follow-up service. SYNTHETIC."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from followup_contracts import ErpSnapshot, OpenPoLine, PromisedDate, PromiseSource

from domain_contracts.provenance import DataOrigin
from msa_backend.followup.app import create_app
from msa_backend.followup.store import FollowupStore


def snapshot(day: int, due: int) -> ErpSnapshot:
    line = OpenPoLine(
        po_id="PO-1",
        line_no=1,
        material_id="M-1",
        supplier_id="S-1",
        supplier_name="Supplier",
        ordered_qty="10",
        unit="PCS",
        due_date=date(2027, 1, due),
    )
    return ErpSnapshot(
        as_of=date(2027, 1, day),
        data_origin=DataOrigin.SYNTHETIC,
        needs=(),
        orders=(line,),
        stock=(),
    )


def dates(store: FollowupStore) -> list[tuple[int, int]]:
    return [(p.known_on.day, p.promised_date.day) for p in store.promises()]


def test_the_history_grows_only_when_the_erp_date_moves(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    for day, due in ((4, 8), (5, 8), (6, 15), (6, 15)):  # the last day is imported twice
        store.save_snapshot(snapshot(day, due), [])
    assert dates(store) == [(4, 8), (6, 15)]
    store.save_snapshot(snapshot(6, 8), [])  # the same day corrected: it did not move after all
    assert dates(store) == [(4, 8)]
    assert store.days() == [date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6)]


def accepted(due: int, quantity: str | None = None) -> PromisedDate:
    return PromisedDate(
        po_id="PO-1",
        line_no=1,
        known_on=date(2027, 1, 4),
        promised_date=date(2027, 1, due),
        quantity=quantity,
        source=PromiseSource.SUPPLIER_REPLY,
    )


def test_the_erp_counts_again_as_soon_as_somebody_changes_it(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 15), [])
    store.add_promises([accepted(8)])
    store.save_snapshot(snapshot(5, 15), [])  # the ERP is not updated yet
    assert dates(store) == [(4, 15), (4, 8)]
    store.save_snapshot(snapshot(6, 8), [])  # now it is
    store.save_snapshot(snapshot(7, 15), [])  # and back again: this must not stay hidden
    assert dates(store) == [(4, 15), (4, 8), (6, 8), (7, 15)]


def test_a_smaller_quantity_stays_when_only_the_date_is_typed_into_the_erp(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 15), [])
    store.add_promises([accepted(8, "6")])
    store.save_snapshot(snapshot(5, 8), [])
    assert dates(store) == [(4, 15), (4, 8)]


def test_the_erp_date_of_the_last_part_ends_a_split(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 8), [])
    parts = [accepted(8, "6"), accepted(18, "4")]
    store.add_promises([p.model_copy(update={"reply_id": "R-0001"}) for p in parts])
    store.save_snapshot(snapshot(5, 18), [])  # everything on the later day
    assert dates(store)[-1] == (5, 18) and store.promises()[-1].quantity is None


def test_a_line_missing_for_one_day_keeps_its_accepted_date(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 8), [])
    store.add_promises([accepted(15)])
    store.save_snapshot(snapshot(5, 8).model_copy(update={"orders": ()}), [])
    store.save_snapshot(snapshot(6, 8), [])
    assert dates(store) == [(4, 8), (4, 15)]


def test_a_new_delivery_leaves_the_accepted_date_of_the_other_one(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 8), [])
    store.add_promises([accepted(15)])
    day = snapshot(5, 8)
    second = day.orders[0].model_copy(update={"schedule_no": 2, "due_date": date(2027, 1, 20)})
    store.save_snapshot(day.model_copy(update={"orders": (*day.orders, second)}), [])
    assert dates(store) == [(4, 8), (4, 15), (5, 20)]


def test_only_this_computer_is_a_valid_address(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "x"))
    assert client.get("/api/followup/health").status_code == 200
    foreign = client.get("/api/followup/health", headers={"Host": "evil.example"})
    assert foreign.status_code == 400


def test_it_refuses_the_cloud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("K_SERVICE", "x")
    with pytest.raises(RuntimeError, match="this computer only"):
        create_app(tmp_path)
