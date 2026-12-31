"""The local service of supplier follow-up. It has no accounts, so it must not run in the cloud."""

from __future__ import annotations

import os
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from msa_backend.errors import ApiError, install_error_handlers
from msa_backend.followup.store import FollowupStore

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


def create_app(root: Path, origins: tuple[str, ...] = (), demo: Path | None = None) -> FastAPI:
    if os.environ.get("K_SERVICE"):
        raise RuntimeError("supplier follow-up has no accounts yet and runs on this computer only")
    app = FastAPI(title="Supplier follow-up (local)", docs_url=None, redoc_url=None)
    app.state.followup_store = FollowupStore(root)
    app.state.origins = origins
    app.state.demo = demo
    install_error_handlers(app)
    # Another website must not reach this service under a name of its own (DNS rebinding).
    hosts = ["localhost", "127.0.0.1", "testserver"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    # The routes use store_of above, so they are imported here.
    from msa_backend.followup import chase_routes, reply_routes, state_routes

    app.state.followup_stop_date = partial(chase_routes.stop_date_with, app.state.followup_store)
    app.include_router(chase_routes.router, prefix=BASE)
    app.include_router(state_routes.router, prefix=BASE)
    app.include_router(reply_routes.router, prefix=BASE)

    @app.get(f"{BASE}/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def create_local_app() -> FastAPI:
    """For uvicorn --factory; see scripts/run_followup.sh."""
    demo = os.environ.get("MSA_FOLLOWUP_DEMO")
    return create_app(
        Path(os.environ["MSA_FOLLOWUP_ROOT"]),
        tuple(os.environ.get("MSA_FOLLOWUP_ORIGINS", "").split(",")),
        Path(demo) if demo else None,
    )
