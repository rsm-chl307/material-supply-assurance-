"""Sign in with Google for the accounts on a short list, with settings of their own (stage M4).

Google says who somebody is; it does not keep others out. That is decided here: the verified
address must be on the list at the first sign-in, and from then on the account is recognised by
``sub``, which never changes. Nothing is stored or logged about an account that is refused.

Everybody has settings of their own and starts without materials. A visitor's settings are part
of the temporary workspace. The settings of an account are kept until the account deletes them.

Drafts and reviewed documents are temporary for everybody. Signing in takes the visitor's along;
signing out leaves a blank workspace, and theirs are back if the account returns in time.
"""

from __future__ import annotations

import hashlib
import hmac
import shutil
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Protocol

import jwt
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from msa_backend.errors import ApiError
from msa_backend.routers.spec_cases import Env, Sample, access
from msa_backend.spec_admin import AdminService
from msa_backend.spec_ai import AiService
from msa_backend.spec_setup import SetupService
from msa_backend.spec_store import Firestore, FirestoreStore, FolderStore, Store, replace_file

CERTS = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")
SIGNED_IN_S = 8 * 3600


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:40]


# -------------------------------------------------------------------------------- identity


@dataclass(frozen=True, slots=True)
class Person:
    sub: str
    email: str  # lower case; only if Google vouches for it


class GoogleTokens:
    """Checks an ID token: signature, audience, issuer, time and the nonce of this workspace."""

    def __init__(self, client_id: str, key: Callable[[str], Any] | None = None) -> None:
        self.client_id = client_id
        if key is None:
            keys = jwt.PyJWKClient(CERTS, lifespan=3600, timeout=5)

            def key(token: str) -> Any:
                return keys.get_signing_key_from_jwt(token).key

        self._key = key

    def person(self, token: str, nonce: str) -> Person:
        try:
            claims = jwt.decode(
                token,
                self._key(token),
                algorithms=["RS256"],
                audience=self.client_id,
                leeway=30,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise ApiError(503, "sign_in_unavailable", "Google cannot be reached") from exc
        except (jwt.PyJWTError, ValueError) as exc:
            raise ApiError(401, "sign_in_failed", "The sign-in could not be verified") from exc
        sent = str(claims.get("nonce", ""))
        if claims["iss"] not in ISSUERS or not hmac.compare_digest(sent.encode(), nonce.encode()):
            raise ApiError(401, "sign_in_failed", "The sign-in could not be verified")
        email = str(claims.get("email", "")).lower()
        # For other addresses Google does not know whether they still belong to the person.
        vouched = claims.get("email_verified") is True and (
            email.endswith("@gmail.com") or bool(claims.get("hd"))
        )
        return Person(str(claims["sub"]), email if vouched else "")


class Directory(Protocol):
    def bind(self, email_key: str, account: str) -> str:
        """The account of this address; ``account`` if it had none."""
        ...

    def store(self, account: str) -> Store: ...


class FolderDirectory:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._lock = threading.Lock()

    def bind(self, email_key: str, account: str) -> str:
        path = self.folder / "accounts" / email_key
        with self._lock:
            if not path.is_file():
                replace_file(path, account)
            return path.read_text("utf-8")

    def store(self, account: str) -> Store:
        return FolderStore(self.folder / "settings" / account)


class FirestoreDirectory:
    def __init__(self, db: Firestore) -> None:
        self.db = db

    def bind(self, email_key: str, account: str) -> str:
        if self.db.create("spec_account_names", email_key, account):
            return account
        return self.db.get(f"spec_account_names/{email_key}") or ""

    def store(self, account: str) -> Store:
        return FirestoreStore(self.db, account)


# -------------------------------------------------------------------------------- settings


@dataclass(frozen=True, slots=True)
class Space:
    """The settings one request works with."""

    admin: AdminService
    setup: SetupService
    register: Path
    account: str | None


def _move(old: Path, new: Path) -> None:
    """Everything in ``old`` goes to ``new``; the names are random, so nothing is replaced."""
    if old.is_dir():
        new.mkdir(mode=0o700, parents=True, exist_ok=True)
        for entry in old.iterdir():
            entry.rename(new / entry.name)


def cases_folder(folder: Path, account: str | None) -> Path:
    return folder / (f"cases-{account}" if account else "cases")


def _drafts(folder: Path, account: str | None) -> Path:
    return folder / "settings" / f"setups-{account or 'visitor'}"


class Accounts:
    def __init__(
        self,
        tokens: GoogleTokens,
        emails: frozenset[str],
        directory: Directory,
        shipped: Path,
        cache: Path,
        samples: Mapping[str, Sample],
        ai: AiService,
        clock: Callable[[], float],
    ) -> None:
        if not emails:
            raise ValueError("name the accounts that may sign in")
        self.tokens, self.emails, self.directory = tokens, emails, directory
        self.shipped, self.samples, self.ai, self.clock = shipped, samples, ai, clock
        self.cache = cache
        self._lock = threading.RLock()
        self._signed_in: dict[str, tuple[str, str, float]] = {}  # visitor -> account, email, end
        self._spaces: dict[tuple[Path, str | None], tuple[AdminService, SetupService]] = {}
        self._admins: dict[str, AdminService] = {}  # account -> settings
        shutil.rmtree(cache, ignore_errors=True)  # register files of an earlier start

    # ------------------------------------------------------------------ who
    def who(self, folder: Path) -> tuple[str, str] | None:
        """(account, address) of this workspace, or None for a visitor."""
        with self._lock:
            account, email, until = self._signed_in.get(folder.name, ("", "", 0.0))
            return (account, email) if until > self.clock() else None

    def sign_in(self, folder: Path, token: str, nonce: str) -> None:
        person = self.tokens.person(token, nonce)
        account = _key(person.sub)
        if person.email not in self.emails or not hmac.compare_digest(
            self.directory.bind(_key(person.email), account).encode(), account.encode()
        ):
            raise ApiError(403, "account_not_allowed", "This account cannot be used here")
        with self._lock:
            admin = self._admins.get(account)
        if admin is None:
            store = self.directory.store(account)
            admin = self._admin(store, self.cache / account)
        else:
            admin.reload()
        with self._lock:
            self._admins[account] = admin
            now = self.clock()
            self._signed_in = {k: v for k, v in self._signed_in.items() if v[2] > now}
            _move(cases_folder(folder, None), cases_folder(folder, account))
            _move(_drafts(folder, None), _drafts(folder, account))
            self._signed_in[folder.name] = (account, person.email, now + SIGNED_IN_S)

    def sign_out(self, folder: Path) -> None:
        """Whoever uses this browser next starts blank."""
        with self._lock:
            if self._signed_in.pop(folder.name, None) is None:
                return
            self._spaces.pop((folder, None), None)
            # The register files next to them stay: reviews of the account refer to them.
            FolderStore(folder / "settings").clear()
            shutil.rmtree(_drafts(folder, None), ignore_errors=True)
        self.ai.password.lock(folder.name)

    # ------------------------------------------------------------------ whose settings
    def _admin(self, store: Store, folder: Path) -> AdminService:
        return AdminService(
            store, self.shipped, folder, None, self.samples, notes=store, blank=True
        )

    def space(self, folder: Path) -> Space:
        who = self.who(folder)
        account = who[0] if who else None
        home = folder / "settings"
        with self._lock:
            found = self._spaces.get((folder, account))
            if found is None:
                for old in [k for k in self._spaces if not k[0].is_dir()]:
                    del self._spaces[old]
                admin = self._admins[account] if account else self._admin(FolderStore(home), home)
                # Drafts and their files stay in the temporary workspace, also with an account.
                drafts = _drafts(folder, account)
                setup = SetupService(admin, self.ai, drafts, quotes=account is None)
                found = self._spaces[(folder, account)] = (admin, setup)
        admin, setup = found
        # A review keeps the settings it was confirmed with, also after signing in or out.
        register = home / admin.register.name
        if not register.is_file():
            replace_file(register, admin.register.read_text("utf-8"))
        return Space(admin, setup, register, account)


# ---------------------------------------------------------------------------------- routes


def _accounts(request: Request) -> Accounts:
    accounts: Accounts | None = request.app.state.spec_accounts
    if accounts is None:
        raise ApiError(404, "not_found", "There are no accounts here")
    return accounts


Known = Annotated[Accounts, Depends(_accounts)]
account_router = APIRouter(
    prefix="/spec/account", tags=["spec-account"], dependencies=[Depends(access)]
)


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    credential: str = Field(min_length=20, max_length=8000, repr=False)


def _status(request: Request, accounts: Accounts, env: Env) -> dict[str, Any]:
    who = accounts.who(env.store.root.parent)
    return {
        "client_id": accounts.tokens.client_id,
        "nonce": request.app.state.spec_nonce(request),
        "email": who[1] if who else None,
    }


@account_router.get("")
def status(request: Request, accounts: Known, env: Env) -> dict[str, Any]:
    return _status(request, accounts, env)


@account_router.post("/sign-in")
def sign_in(request: Request, accounts: Known, env: Env, body: SignIn) -> dict[str, Any]:
    nonce = request.app.state.spec_nonce(request)
    accounts.sign_in(env.store.root.parent, body.credential, nonce)
    return _status(request, accounts, env)


@account_router.post("/sign-out")
def sign_out(request: Request, accounts: Known, env: Env) -> dict[str, Any]:
    accounts.sign_out(env.store.root.parent)
    return _status(request, accounts, env)
