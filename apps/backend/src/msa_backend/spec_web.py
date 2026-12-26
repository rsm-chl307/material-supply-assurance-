"""SPEC review for anonymous website visitors: temporary workspaces, nothing kept (ADR-040).

The rules version needs no LLM. The AI-assisted version (``spec_ai``) is off unless configured.

A separate small application, so the website's planning API is not slowed down and nothing else
of this backend is reachable. The browser sees it under ``/api/spec`` on the site's own address.

Each visitor gets a private workspace: a random cookie names a directory, and only the hash of
the cookie is stored. The workspace is deleted when the visitor asks for it, after a period
without activity, or when the service restarts. Names are self-declared; there is no account.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.review import Choice, forget_documents

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError, error_body, install_error_handlers
from msa_backend.logging_config import configure_logging
from msa_backend.middleware import RequestIdMiddleware
from msa_backend.routers import spec_cases
from msa_backend.routers.spec_cases import Configured, Sample
from msa_backend.spec_accounts import (
    Accounts,
    Directory,
    FirestoreDirectory,
    FolderDirectory,
    GoogleTokens,
    account_router,
    cases_folder,
)
from msa_backend.spec_admin import AdminService, PostgresVersions, admin_router
from msa_backend.spec_ai import AiService, AiSettings, ai_router
from msa_backend.spec_cases import CaseStore, StoreError
from msa_backend.spec_gate import CLIENT_HEADER, KEY_HEADER, Gate
from msa_backend.spec_password import PasswordGate
from msa_backend.spec_setup import SetupService, setup_router
from msa_backend.spec_store import Firestore

BASE = "/api/spec"
COOKIE = "spec_session"
CSRF_HEADER = "X-CSRF-Token"
_WORKSPACE = re.compile(r"^[0-9a-f]{64}$")
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}
MB = 1024 * 1024
logger = logging.getLogger("msa_backend.spec_web")


class WebSettings(BaseSettings):
    """``MSA_SPEC_WEB_*`` environment variables. Only the proxy key is a secret."""

    model_config = SettingsConfigDict(env_prefix="MSA_SPEC_WEB_", extra="ignore", frozen=True)

    root: Path
    register_file: Path
    samples_dir: Path | None = None
    origins: str = ""  # comma-separated web origins that may change data
    cookie_secure: bool = True
    idle_s: int = Field(default=4 * 3600, gt=0)
    max_workspaces: int = Field(default=50, gt=0)
    max_documents: int = Field(default=10, gt=0)
    max_upload_mb: int = Field(default=10, gt=0, le=20)
    max_pages: int = Field(default=60, gt=0, le=200)
    max_total_mb: int = Field(default=400, gt=0)  # Cloud Run keeps /tmp in memory
    read_timeout_s: float = Field(default=60, gt=0)
    proxy_key: str = Field(default="", repr=False)  # required on Cloud Run (spec_gate)
    new_per_hour: int = Field(default=20, gt=0)  # new workspaces per visitor address
    work_per_10_min: int = Field(default=200, gt=0)  # changes per visitor address
    # Material settings for an administrator (ADR-046); off unless all three are given.
    admin_database_url: str = Field(default="", repr=False)
    admin_password_salt_hex: str = Field(default="", repr=False)
    admin_password_scrypt_hex: str = Field(default="", repr=False)

    # Sign in with Google and settings per person (stage M4); replaces the administrator.
    google_client_id: str = ""
    account_emails: str = Field(default="", repr=False)  # comma-separated; may sign in
    account_store: str = ""  # a folder on this computer, or firestore:PROJECT_ID

    @property
    def emails(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.account_emails.split(",") if e.strip())

    @property
    def admin_complete(self) -> bool:
        return bool(
            self.admin_database_url
            and self.admin_password_salt_hex
            and self.admin_password_scrypt_hex
        )

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset(o.strip().rstrip("/") for o in self.origins.split(",") if o.strip())


def load_samples(folder: Path | None) -> dict[str, Sample]:
    """``samples.json`` is written by ``scripts/build_spec_samples.py``."""
    if folder is None:
        return {}
    out = {}
    for s in json.loads((folder / "samples.json").read_text("utf-8"))["samples"]:
        path = folder / s["file"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != s["sha256"]:
            raise ValueError(f"sample {s['id']} does not match its hash")
        origin = DataOrigin(s.get("origin", "SYNTHETIC")).value
        if origin != "SYNTHETIC" and os.environ.get("K_SERVICE"):
            raise ValueError("only SYNTHETIC samples may be shown on the website")
        out[s["id"]] = Sample(path, Choice(**s["choice"]), s.get("group", "basic"), origin)
    return out


class Workspaces:
    """One directory per visitor below ``root``; the age of ``seen`` is the idle time."""

    KEEP_ACTIVE_S = 600  # a visitor active this recently is never displaced by a new one

    def __init__(self, settings: WebSettings, clock: Callable[[], float] = time.time) -> None:
        self.settings, self.clock = settings, clock
        self._lock = threading.Lock()

    def _dir(self, token: str) -> Path:
        return self.settings.root / hashlib.sha256(token.encode()).hexdigest()

    def _all(self) -> list[tuple[float, Path]]:
        """Only directories this class made, oldest first."""
        if not self.settings.root.is_dir():
            return []
        marks = (p / "seen" for p in self.settings.root.iterdir() if _WORKSPACE.fullmatch(p.name))
        return sorted((m.stat().st_mtime, m.parent) for m in marks if m.is_file())

    def _touch(self, folder: Path) -> None:
        now = self.clock()
        (folder / "seen").touch(mode=0o600)
        os.utime(folder / "seen", (now, now))

    def _remove(self, folder: Path) -> None:
        shutil.rmtree(folder, ignore_errors=True)
        forget_documents()

    def sweep(self) -> None:
        with self._lock:
            self._sweep()

    def _sweep(self) -> None:
        for seen, folder in self._all():
            if self.clock() - seen > self.settings.idle_s:
                self._remove(folder)

    def find(self, token: str | None) -> Path | None:
        if not token:
            return None
        folder = self._dir(token)
        with self._lock:
            self._sweep()
            if not (folder / "seen").is_file():
                return None
            self._touch(folder)
        return folder

    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sweep()
            existing = self._all()
            if len(existing) >= self.settings.max_workspaces:
                seen, oldest = existing[0]
                if self.clock() - seen < self.KEEP_ACTIVE_S:
                    raise ApiError(503, "busy", "Too many visitors at the moment; try again later")
                self._remove(oldest)
            folder = self._dir(token)
            folder.mkdir(mode=0o700, parents=True)
            self._touch(folder)
        return token

    def delete(self, folder: Path) -> None:
        with self._lock:
            self._remove(folder)

    def stored_bytes(self) -> int:
        root = self.settings.root
        folders = (f for f in root.iterdir() if _WORKSPACE.fullmatch(f.name))
        return sum(p.stat().st_size for f in folders for p in f.rglob("*") if p.is_file())


def csrf_token(token: str) -> str:
    """Derived from the secret cookie, which page scripts cannot read."""
    return hmac.new(token.encode(), b"csrf", hashlib.sha256).hexdigest()


def google_nonce(token: str) -> str:
    """Ties Google's answer to this workspace, so a copied one is useless elsewhere."""
    return hmac.new(token.encode(), b"google", hashlib.sha256).hexdigest()


def create_app(
    settings: WebSettings | None = None,
    clock: Callable[[], float] = time.time,
    ai: AiService | None = None,
    admin: AdminService | None = None,
    tokens: GoogleTokens | None = None,
) -> FastAPI:
    settings = settings or WebSettings()  # from the environment
    configure_logging("INFO")
    if os.environ.get("K_SERVICE") and not (settings.proxy_key and settings.cookie_secure):
        raise ValueError("on Cloud Run the proxy key and secure cookies are required")
    gate = None
    if settings.proxy_key:
        gate = Gate(settings.proxy_key, settings.new_per_hour, settings.work_per_10_min, clock)
    samples = load_samples(settings.samples_dir)
    spaces = Workspaces(settings, clock)
    spaces.sweep()
    reading = threading.BoundedSemaphore(1)  # one untrusted file at a time
    ai = ai or AiService(
        AiSettings(),
        clock,
        replies=settings.samples_dir / "ai_replies" if settings.samples_dir else None,
    )
    accounts = None
    if settings.google_client_id:
        if admin is not None or settings.admin_complete:
            raise ValueError("use either accounts or the administrator password")
        kind, _, project = settings.account_store.partition("firestore:")
        directory: Directory
        if project and not kind:
            directory = FirestoreDirectory(Firestore(project))
        elif os.environ.get("K_SERVICE") or not settings.account_store:
            raise ValueError("say where the settings of the accounts are kept")
        else:
            directory = FolderDirectory(Path(settings.account_store))
        accounts = Accounts(
            tokens or GoogleTokens(settings.google_client_id),
            settings.emails,
            directory,
            settings.register_file,
            settings.root / "account-registers",
            samples,
            ai,
            clock,
        )
    if admin is None and settings.admin_complete:
        if os.environ.get("K_SERVICE"):
            raise ValueError("material settings are for this computer only (ADR-046)")
        admin = AdminService(
            PostgresVersions(settings.admin_database_url),
            settings.register_file,
            settings.root / "settings",
            PasswordGate(
                "admin",
                settings.admin_password_salt_hex,
                settings.admin_password_scrypt_hex,
                clock,
            ),
            samples,
        )

    def probe(path: Path) -> None:
        if not reading.acquire(timeout=20):
            raise StoreError(503, "busy", "Other files are being read; try again shortly")
        try:
            args = [str(path), str(settings.register_file), str(settings.max_pages)]
            done = subprocess.run(
                [sys.executable, "-m", "msa_backend.spec_probe", *args],
                timeout=settings.read_timeout_s,
                capture_output=True,
                check=False,
                env={"PATH": os.environ.get("PATH", ""), "OPENBLAS_NUM_THREADS": "1"},
            )
        except subprocess.TimeoutExpired as exc:
            raise StoreError(422, "too_complex", "Reading this file takes too long") from exc
        finally:
            reading.release()
        if done.returncode == 2:
            raise StoreError(
                413, "too_many_pages", f"The PDF has more than {settings.max_pages} pages"
            )
        if done.returncode != 0:
            raise StoreError(422, "unreadable_file", "The file cannot be read")

    def check_change(request: Request, token: str) -> None:
        origin = request.headers.get("origin")
        if origin is not None and origin.rstrip("/") not in settings.allowed_origins:
            raise ApiError(403, "origin_not_allowed", "Requests from other websites are refused")
        if not hmac.compare_digest(
            request.headers.get(CSRF_HEADER, "").encode(), csrf_token(token).encode()
        ):
            raise ApiError(403, "csrf_failed", "The page is out of date; reload it")

    def workspace(request: Request) -> Path:
        token = request.cookies.get(COOKIE)
        folder = spaces.find(token)
        if token is None or folder is None:
            raise ApiError(401, "session_required", "The temporary workspace no longer exists")
        if request.method not in ("GET", "HEAD"):
            check_change(request, token)
        return folder

    def access(request: Request, _: Response) -> Configured:
        folder = workspace(request)
        space = accounts.space(folder) if accounts else None
        store = CaseStore(cases_folder(folder, space.account if space else None))
        now, new = (space.admin, space.setup) if space else (admin, setup)
        shown = space.register if space else now.register if now else settings.register_file

        def before_upload(size: int) -> None:
            if len(store.case_ids()) >= settings.max_documents:
                raise StoreError(409, "too_many_documents", "Remove documents before adding more")
            room(size)

        def room(size: int) -> None:
            if spaces.stored_bytes() + size > settings.max_total_mb * MB:
                raise StoreError(503, "busy", "The service has no room at the moment")

        return Configured(
            store,
            shown,
            base=BASE,
            max_bytes=settings.max_upload_mb * MB,
            max_pages=settings.max_pages,
            samples=samples,
            before_upload=before_upload,
            probe=probe,
            snapshots=shown.parent if now else None,
            signed=now.signed if now else None,
            learn=new.learn if new else None,
            room=room,
            admin=now,
            setup=new,
            may_ask_ai=space is None or space.account is not None,
        )

    async def sweep_regularly() -> None:
        while True:
            await asyncio.sleep(600)
            await asyncio.to_thread(spaces.sweep)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Delete idle workspaces also when no new visitor comes."""
        task = asyncio.create_task(sweep_regularly())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    app = FastAPI(
        title="SPEC review (web)",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.spec_access = access
    app.state.spec_ai = ai
    app.state.spec_accounts = accounts
    app.state.spec_nonce = lambda request: google_nonce(request.cookies.get(COOKIE, ""))
    app.state.spec_setup = setup = SetupService(admin, ai) if admin else None
    app.state.spec_admin = admin
    install_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)

    @app.middleware("http")
    async def headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            if gate is not None and request.url.path != f"{BASE}/health":
                creates = request.url.path == f"{BASE}/session" and request.method == "GET"
                token = request.cookies.get(COOKIE)
                if creates and token:
                    creates = await asyncio.to_thread(spaces.find, token) is None
                sent = request.headers
                gate.check(
                    sent.get(KEY_HEADER, ""), sent.get(CLIENT_HEADER, ""), request.method, creates
                )
            response = await call_next(request)
        except ApiError as exc:
            response = JSONResponse(error_body(exc.code, exc.message), exc.status_code)
        for k, v in _HEADERS.items():
            response.headers.setdefault(k, v)
        return response

    @app.get(f"{BASE}/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "assessment_version": ASSESSMENT_VERSION}

    @app.get(f"{BASE}/session")
    def session(request: Request, response: Response) -> dict[str, Any]:
        """The only route that creates a workspace."""
        token = request.cookies.get(COOKIE)
        new = spaces.find(token) is None
        if token is None or new:
            token = spaces.create()
            response.set_cookie(
                COOKIE,
                token,
                max_age=settings.idle_s,
                httponly=True,
                secure=settings.cookie_secure,
                samesite="lax",
                path=BASE,
            )
        return {"csrf_token": csrf_token(token), "new": new, "idle_hours": settings.idle_s / 3600}

    @app.delete(f"{BASE}/session")
    def clear(request: Request, response: Response) -> dict[str, bool]:
        folder = workspace(request)
        if accounts:
            accounts.sign_out(folder)
        spaces.delete(folder)
        response.delete_cookie(COOKIE, path=BASE)
        return {"deleted": True}

    app.include_router(spec_cases.router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    app.include_router(admin_router, prefix="/api")
    app.include_router(setup_router, prefix="/api")
    app.include_router(account_router, prefix="/api")
    logger.info("spec web app created", extra={"samples": len(samples)})
    return app
