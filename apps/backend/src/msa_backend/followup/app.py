"""The local service of supplier follow-up. It has no accounts, so it must not run in the cloud."""

from __future__ import annotations

import json
import logging
import os
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from msa_backend.errors import ApiError, install_error_handlers
from msa_backend.followup import assistant_ai
from msa_backend.followup.mailbox import Mailbox
from msa_backend.followup.store import FollowupStore
from msa_backend.routers import spec_cases

BASE = "/api/followup"
HEADER = "x-followup"


def store_of(request: Request) -> FollowupStore:
    """The store; a change is refused unless it comes from the page."""
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin is not None and origin not in request.app.state.origins:
            raise ApiError(403, "origin_not_allowed", "Requests from other websites are refused")
        if request.headers.get(HEADER) != "1":
            raise ApiError(403, "header_missing", "The request does not come from the page")
    store: FollowupStore = request.app.state.followup_store
    return store


def create_app(
    root: Path,
    origins: tuple[str, ...] = (),
    demo: Path | None = None,
    mart: str | None = None,
    mail: Path | None = None,
    register: Path | None = None,
) -> FastAPI:
    if os.environ.get("K_SERVICE"):
        raise RuntimeError("supplier follow-up has no accounts yet and runs on this computer only")
    app = FastAPI(title="Supplier follow-up (local)", docs_url=None, redoc_url=None)
    app.state.followup_store = FollowupStore(root)
    app.state.origins = origins
    app.state.demo = demo
    app.state.mart = mart  # address of the marts of the ERP pipeline; None: files only
    app.state.mailbox = Mailbox(mail) if mail is not None and mail.is_dir() else None
    app.state.assistant_ai = None  # no model: the assistant works by rules
    # A case keeps the fixed order: with a model it found nothing more (ASSISTANT_TRIAL_CA191.md).
    app.state.case_ai = None
    app.state.spec_register = register  # limits of SpecGuard
    specs = Path(__file__).with_name("material_specs.json")
    app.state.material_specs = json.loads(specs.read_text("utf-8"))
    install_error_handlers(app)
    # Another website must not reach this service under a name of its own (DNS rebinding).
    hosts = ["localhost", "127.0.0.1", "testserver"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    # The routes use store_of above, so they are imported here.
    from msa_backend.followup import (
        assistant_routes,
        chase_routes,
        mail_routes,
        meeting_routes,
        reply_routes,
        state_routes,
        trial_routes,
    )

    app.state.spec_access = mail_routes.spec_access
    app.state.followup_stop_date = partial(chase_routes.stop_date_with, app.state.followup_store)
    app.include_router(chase_routes.router, prefix=BASE)
    app.include_router(state_routes.router, prefix=BASE)
    app.include_router(reply_routes.router, prefix=BASE)
    app.include_router(meeting_routes.router, prefix=BASE)
    app.include_router(mail_routes.router, prefix=BASE)
    app.include_router(trial_routes.router, prefix=BASE)
    app.include_router(assistant_routes.router, prefix=BASE)
    app.include_router(spec_cases.router, prefix=BASE)  # SpecGuard for the cases of the mails

    @app.get(f"{BASE}/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def create_local_app() -> FastAPI:
    """For uvicorn --factory; see scripts/run_followup.sh."""
    demo = os.environ.get("MSA_FOLLOWUP_DEMO")
    mail = os.environ.get("MSA_FOLLOWUP_MAIL")
    register = os.environ.get("MSA_FOLLOWUP_REGISTER")
    app = create_app(
        Path(os.environ["MSA_FOLLOWUP_ROOT"]),
        tuple(os.environ.get("MSA_FOLLOWUP_ORIGINS", "").split(",")),
        Path(demo) if demo else None,
        os.environ.get("MSA_ERP_DEMO_MART_URL") or None,
        Path(mail) if mail else None,
        Path(register) if register else None,
    )
    app.state.assistant_ai = assistant_ai.from_environment(
        os.environ, app.state.followup_store.root
    )
    # With the ERP pipeline the data are there without a click. If it does not answer now, the
    # page still opens and says so (GET /source).
    from msa_backend.followup.state_routes import start_example

    store = app.state.followup_store
    if app.state.mart and app.state.demo and not store.days():
        try:
            start_example(store, app.state.demo, app.state.mart)
        except (ApiError, FileNotFoundError):
            logging.getLogger(__name__).warning("the ERP data could not be loaded at the start")
    return app
