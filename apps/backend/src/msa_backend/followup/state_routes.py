"""The state of the local service and the SYNTHETIC example (docs/architecture/FOLLOWUP_API.md)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from fastapi import APIRouter, Request
from followup_contracts import ChaseSettings
from order_followup.chase.fields import KINDS, Kind
from pydantic import BaseModel, ConfigDict

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.followup.chase_routes import (
    CommitBody,
    CommitFile,
    Store,
    chase_list,
    commit_day,
    preview_of,
    save_day,
    summary_of,
)
from msa_backend.followup.erp_source import read_freshness, read_morning
from msa_backend.followup.store import FollowupStore

router = APIRouter()


class DemoDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date


DEMO_FILES: dict[Kind, str] = {"needs": "needs.csv", "orders": "orders.xlsx", "stock": "stock.csv"}


def demo_folder(request: Request) -> Path:
    folder: Path | None = request.app.state.demo
    if folder is None or not (folder / "manifest.json").exists():
        raise ApiError(404, "demo_missing", "The example files are not on this computer")
    return folder


def load_demo_day(store: FollowupStore, folder: Path, mart: str | None, day: date) -> None:
    """From the pipeline if it is connected; else as if the user had chosen the three files."""
    if mart is not None:
        save_day(store, *read_morning(mart, day))
        return
    uploads: dict[Kind, tuple[str, bytes]] = {}
    files: dict[Kind, CommitFile] = {}
    for kind in KINDS:
        name = DEMO_FILES[kind]
        data = (folder / "days" / str(day) / name).read_bytes()
        preview = preview_of(store, kind, name, data)
        uploads[kind] = (name, data)
        files[kind] = CommitFile(
            mapping={f.name: f.column for f in preview.fields},
            exported_at=preview.exported_at,
            warehouses=preview.warehouses,
        )
    commit_day(store, CommitBody(as_of=day, files=files), uploads, DataOrigin.SYNTHETIC)


def start_example(store: FollowupStore, folder: Path, mart: str | None) -> None:
    """The example from its first day; what was there before is gone."""
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    if mart is None and manifest.get("needs_erp"):
        raise ApiError(503, "erp_unreachable", "This example is only in the ERP database")
    if mart is not None:
        read_morning(mart, date.fromisoformat(manifest["start_day"]))  # can it be read at all?
    store.clear()
    store.write("demo", {"loaded": True})
    if manifest.get("holidays"):  # goods are not received on these days
        store.save_settings(ChaseSettings(holidays=manifest["holidays"]))
    for day in manifest["days"]:
        if day <= manifest["start_day"]:
            load_demo_day(store, folder, mart, date.fromisoformat(day))


def state_of(request: Request, store: FollowupStore) -> dict[str, Any]:
    with store.lock:
        days = store.days()
        demo = bool(store.read("demo"))
        statuses = [store.read(f"replies/{name}")["status"] for name in store.names("replies")]
        summary = {"stop_count": 0, "undetermined_count": 0}
        files: list[dict[str, Any]] = []
        if days:
            chase = chase_list(store)
            summary = summary_of(chase)
            files = [f.model_dump(mode="json") for f in chase.files]
        days_left = 0
        demo_days: list[str] = []
        folder: Path | None = request.app.state.demo
        if demo and days and folder is not None and (folder / "manifest.json").exists():
            manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
            demo_days = manifest["days"]
            days_left = len([d for d in demo_days if d > str(days[-1])])
        return {
            "as_of": str(days[-1]) if days else None,
            "days": [str(d) for d in days],
            "files": files,
            "open_replies": statuses.count("OPEN"),
            "waiting_replies": statuses.count("WAITING"),
            **summary,
            "demo": demo,
            "demo_days": demo_days,
            "demo_days_left": days_left,
        }


@router.get("/state")
def get_state(request: Request, store: Store) -> dict[str, Any]:
    return state_of(request, store)


@router.post("/demo")
def load_demo(request: Request, store: Store) -> dict[str, Any]:
    folder = demo_folder(request)
    with store.lock:
        if store.days() and not store.read("demo"):
            raise ApiError(409, "data_present", "Delete your data before you load the example")
        start_example(store, folder, request.app.state.mart)
        return state_of(request, store)


@router.post("/demo/next-day")
def next_demo_day(request: Request, store: Store) -> dict[str, Any]:
    folder = demo_folder(request)
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    with store.lock:
        if not store.read("demo"):
            raise ApiError(409, "demo_not_loaded", "Load the example first")
        coming = [d for d in manifest["days"] if d > str(store.days()[-1])]
        if not coming:
            raise ApiError(409, "demo_finished", "The example has no further day")
        load_demo_day(store, folder, request.app.state.mart, date.fromisoformat(coming[0]))
        return state_of(request, store)


@router.post("/demo/day")
def go_to_demo_day(body: DemoDay, request: Request, store: Store) -> dict[str, Any]:
    """Imports the example up to this day. An earlier day is only looked at: GET /chase?day=."""
    folder = demo_folder(request)
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    with store.lock:
        if not store.read("demo"):
            raise ApiError(409, "demo_not_loaded", "Load the example first")
        if str(body.day) not in manifest["days"]:
            raise ApiError(404, "day_unknown", "The example has no such day")
        latest = str(store.days()[-1])
        for day in manifest["days"]:
            if latest < day <= str(body.day):
                load_demo_day(store, folder, request.app.state.mart, date.fromisoformat(day))
        return state_of(request, store)


@router.get("/source")
def get_source(request: Request, store: Store) -> dict[str, Any]:
    """Where the data come from and how fresh they are."""
    mart: str | None = request.app.state.mart
    if mart is None:
        return {"kind": "FILES"}
    days = store.days()
    shown = days[-1] if days else None
    return {"kind": "ERP", **read_freshness(mart, shown)}


@router.post("/source/refresh")
def refresh_source(request: Request, store: Store) -> dict[str, Any]:
    """Replace the shown ERP morning after the pipeline has run again."""
    mart: str | None = request.app.state.mart
    if mart is None:
        raise ApiError(409, "erp_not_connected", "This source uses files, not the ERP")
    with store.lock:
        days = store.days()
        if not days or any(f.name != "ERP" for f in store.files(days[-1])):
            raise ApiError(409, "erp_day_missing", "There is no ERP morning to refresh")
        shown = days[-1]
        previous = store.snapshot(shown)
        try:
            morning = read_morning(mart, shown)
        except psycopg.Error as error:
            raise ApiError(503, "erp_unreachable", "The ERP data cannot be read now") from error
        changed = previous != morning[0]
        save_day(store, *morning)
        return {**state_of(request, store), "refreshed_day": str(shown), "changed": changed}


@router.get("/demo/messages")
def demo_messages(request: Request, store: Store) -> list[dict[str, Any]]:
    if not store.read("demo") or not store.days():
        return []
    path = demo_folder(request) / "messages" / f"{store.days()[-1]}.json"
    messages: list[dict[str, Any]] = json.loads(path.read_text("utf-8")) if path.exists() else []
    return messages


@router.delete("/data")
def delete_data(request: Request, store: Store) -> dict[str, Any]:
    store.clear()
    return state_of(request, store)
