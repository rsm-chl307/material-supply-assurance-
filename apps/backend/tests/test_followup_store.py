"""The store and the door of the local follow-up service. SYNTHETIC."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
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


def test_an_accepted_date_is_not_counted_again_when_the_erp_shows_it(tmp_path: Path) -> None:
    store = FollowupStore(tmp_path / "x")
    store.save_snapshot(snapshot(4, 8), [])
    accepted = PromisedDate(
        po_id="PO-1",
        line_no=1,
        known_on=date(2027, 1, 4),
        promised_date=date(2027, 1, 15),
        source=PromiseSource.SUPPLIER_REPLY,
    )
    store.add_promises([accepted])
    store.save_snapshot(snapshot(5, 8), [])  # the ERP is not updated yet
    store.save_snapshot(snapshot(6, 15), [])
    assert dates(store) == [(4, 8), (4, 15)]
    store.save_snapshot(snapshot(7, 22), [])
    assert dates(store) == [(4, 8), (4, 15), (7, 22)]


def test_it_refuses_the_cloud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("K_SERVICE", "x")
    with pytest.raises(RuntimeError, match="this computer only"):
        create_app(tmp_path)
