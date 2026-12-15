"""FastAPI application factory."""

from __future__ import annotations

import logging

from fastapi import FastAPI

from msa_backend import __version__
from msa_backend.errors import install_error_handlers
from msa_backend.logging_config import configure_logging
from msa_backend.middleware import RequestIdMiddleware
from msa_backend.probes import DatabaseProbe, postgres_probe
from msa_backend.routers import contracts, live_llm, system
from msa_backend.settings import Settings

logger = logging.getLogger("msa_backend")


def create_app(
    settings: Settings | None = None, *, database_probe: DatabaseProbe | None = None
) -> FastAPI:
    """Build the app. ``settings`` defaults to the environment; tests inject their own."""
    settings = settings if settings is not None else Settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Material Supply Assurance Platform API", version=__version__)
    app.state.settings = settings
    app.state.database_probe = database_probe if database_probe is not None else postgres_probe

    install_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)

    app.include_router(system.router)
    app.include_router(contracts.router)
    app.include_router(live_llm.router)

    logger.info(
        "app created",
        extra={
            "env": settings.env.value,
            "database": settings.masked_database_url or "not-configured",
            "llm_kill_switch_active": settings.llm_kill_switch_active,
            "four_eyes": settings.four_eyes,
        },
    )
    return app
