"""Accounts: who may sign in, and whose settings are used. Own test key, no network, no LLM."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from test_spec_admin import THICKER, WHO, A, body, confirm, thickness
from test_spec_ai import model  # noqa: F401 - fixture
from test_spec_setup import COMPANY, REPLY, add, begin
from test_spec_web import SHEET, Site, error, register, upload  # noqa: F401 - fixture

from msa_backend.errors import ApiError
from msa_backend.spec_accounts import FirestoreDirectory, FolderDirectory, GoogleTokens
from msa_backend.spec_ai import AiService, AiSettings
from msa_backend.spec_store import Conflict, Firestore
from msa_backend.spec_web import create_app

CLIENT = "test.apps.googleusercontent.com"
ACCOUNT = "/api/spec/account"
OWNER = {"sub": "1001", "email": "owner@gmail.com"}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class AccountSite(Site):
    def __init__(self, tmp: Path, register: Path) -> None:  # noqa: F811
        super().__init__(tmp, register)
        self.kept = tmp / "kept"
        self.settings = self.settings.model_copy(
            update={
                "google_client_id": CLIENT,
                "account_emails": " Owner@gmail.com, boss@company.example",
                "account_store": str(self.kept),
            }
        )
        self.start()

    def start(self) -> None:
        tokens = GoogleTokens(CLIENT, lambda _: KEY.public_key())
        self.app = create_app(self.settings, self.clock, tokens=tokens)


@pytest.fixture
def site(tmp_path: Path, register: Path) -> AccountSite:  # noqa: F811
    return AccountSite(tmp_path, register)


def token(c: TestClient, key: Any = KEY, **claims: Any) -> str:
    now = int(time.time())
    data = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT,
        "iat": now,
        "exp": now + 3600,
        "nonce": c.get(ACCOUNT).json()["nonce"],
        "email_verified": True,
        **OWNER,
        **claims,
    }
    return jwt.encode(data, key, algorithm="RS256")


def sign_in(c: TestClient, **claims: Any) -> Any:
    return c.post(f"{ACCOUNT}/sign-in", json={"credential": token(c, **claims)})


def owner(site: AccountSite) -> TestClient:
    c = site.visitor()
    assert sign_in(c).json()["email"] == "owner@gmail.com"
    return c


def codes(c: TestClient) -> list[str]:
    return [m["code"] for m in c.get(f"{A}/materials").json()]


@pytest.mark.parametrize(
    "claims",
    [
        {"key": OTHER_KEY},
        {"aud": "another.apps.googleusercontent.com"},
        {"iss": "https://evil.example"},
        {"exp": int(time.time()) - 3600},
        {"nonce": "copied from another visitor"},
    ],
)
def test_a_forged_or_copied_sign_in_is_refused(site: AccountSite, claims: Any) -> None:
    c = site.visitor()
    assert error(sign_in(c, **claims)) == (401, "sign_in_failed")
    assert c.get(ACCOUNT).json()["email"] is None


def test_an_unsigned_token_is_refused(site: AccountSite) -> None:
    c = site.visitor()
    nonce = c.get(ACCOUNT).json()["nonce"]
    claims = {"iss": "accounts.google.com", "aud": CLIENT, "nonce": nonce, **OWNER}
    bad = jwt.encode({**claims, "iat": 1, "exp": 9999999999}, "", algorithm="none")
    assert error(c.post(f"{ACCOUNT}/sign-in", json={"credential": bad}))[0] == 401


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "2", "email": "someone@gmail.com"},
        {"email_verified": False},
        {"sub": "3", "email": "boss@company.example"},  # Google does not run this address
        {"sub": "4"},  # the same address, another account
    ],
)
def test_other_accounts_are_refused_and_leave_nothing(site: AccountSite, claims: Any) -> None:
    owner(site)
    before = sorted(p.name for p in site.kept.rglob("*"))
    c = site.visitor()
    assert error(sign_in(c, **claims)) == (403, "account_not_allowed")
    assert c.get(ACCOUNT).json()["email"] is None
    assert sorted(p.name for p in site.kept.rglob("*")) == before


def test_a_company_address_needs_google_as_its_provider(site: AccountSite) -> None:
    c = site.visitor()
    done = sign_in(c, sub="5", email="boss@company.example", hd="company.example")
    assert done.status_code == 200


def test_everybody_starts_blank_and_can_load_the_examples(site: AccountSite) -> None:
    c = site.visitor()
    assert codes(c) == []
    config = c.get("/api/spec/config").json()
    assert config["families"] == {} and config["samples"] == []
    assert c.post("/api/spec/samples/glass?actor=Lin").status_code == 404
    case = upload(c, SHEET).json()  # without materials there is nothing to propose
    assert case["material_guess"]["proposed"] == []
    assert len(c.post(f"{A}/examples").json()) == 5
    assert len(c.post(f"{A}/examples").json()) == 5  # not twice
    config = c.get("/api/spec/config").json()
    assert len(config["families"]) == 5 and config["samples"]
    assert codes(site.visitor()) == []  # only for this visitor


def test_settings_of_the_account_survive_a_restart_and_stay_private(site: AccountSite) -> None:
    c = owner(site)
    c.post(f"{A}/examples")
    assert c.post(f"{A}/materials/SOLAR_GLASS", json=body(1, THICKER, **WHO)).status_code == 200
    case = confirm(c, upload(c, SHEET).json())
    assert thickness(case) == "FAIL"
    c.post(f"{ACCOUNT}/sign-out")
    assert codes(c) == []  # the visitor's own, still blank
    assert sign_in(c).status_code == 200
    again = c.get(f"/api/spec/cases/{case['case_id']}").json()
    assert thickness(again) == "FAIL"  # keeps the settings it was confirmed with
    site.start()
    c = owner(site)
    assert c.get(f"{A}/materials/SOLAR_GLASS").json()["version"] == 2
    kept = [p for p in site.kept.rglob("*") if p.is_file()]
    assert not any(b"owner@gmail.com" in p.read_bytes() for p in kept)  # no address is stored


def test_export_and_delete_everything(site: AccountSite) -> None:
    c = owner(site)
    c.post(f"{A}/examples")
    got = c.get(f"{A}/export").json()
    assert len(got["materials"]) == 5 and got["materials"][0]["settings"]["ctqs"]
    assert c.delete(f"{A}/materials").json() == []
    site.start()
    assert codes(owner(site)) == []


def test_only_the_account_may_ask_the_ai(site: AccountSite) -> None:
    c = site.visitor()
    assert c.get(f"{A}/setup-options").json()["ai_after_sign_in"] is True
    draft = c.post(f"{A}/setups", json={"name": "Backsheet"}).json()["id"]
    refused = c.post(f"{A}/setups/{draft}/propose", json={"consent": True})
    assert error(refused) == (403, "sign_in_required")
    c = owner(site)
    assert c.get(f"{A}/setup-options").json()["ai_after_sign_in"] is False
    assert c.get(f"{A}/setups").json() == []


def test_signing_in_is_enough_for_ai_proposals(site: AccountSite, model: Any) -> None:  # noqa: F811
    """No AI password: that one belongs to the AI version of a review and stays locked."""
    model.setup = REPLY
    settings = AiSettings(
        enabled=True,
        password_salt_hex="00" * 16,
        password_scrypt_hex="00" * 32,
        ledger=site.kept.parent / "ledger.sqlite3",
        api_url=model.url,
    )
    ai = AiService(settings, site.clock, {"OPENAI_API_KEY": "not-a-key"})
    tokens = GoogleTokens(CLIENT, lambda _: KEY.public_key())
    site.app = create_app(site.settings, site.clock, ai, tokens=tokens)

    visitor = site.visitor()
    assert visitor.get(f"{A}/setup-options").json()["ai"] is False
    refused = visitor.post(f"{A}/setups/{begin(visitor)}/propose", json={"consent": True})
    assert error(refused) == (403, "sign_in_required")

    c = owner(site)
    assert c.get(f"{A}/setup-options").json()["ai"] is True
    draft = begin(c)
    assert add(c, draft, "own.csv", "COMPANY_SPEC", COMPANY).status_code == 201
    no_consent = c.post(f"{A}/setups/{draft}/propose", json={"consent": False})
    assert error(no_consent) == (403, "ai_consent_required")
    done = c.post(f"{A}/setups/{draft}/propose", json={"consent": True}).json()
    assert [i["name_en"] for i in done["items"]] == ["Thickness", "Peel strength"]
    assert c.get("/api/spec/ai").json()["unlocked"] is False


def test_signing_out_leaves_a_blank_workspace_and_loses_nothing(site: AccountSite) -> None:
    c = site.visitor()
    c.post(f"{A}/examples")
    begun, case = begin(c), upload(c, SHEET).json()["case_id"]

    def seen() -> tuple[list[str], list[str]]:
        cases = [x["case_id"] for x in c.get("/api/spec/cases").json()]
        return [d["id"] for d in c.get(f"{A}/setups").json()], cases

    assert sign_in(c).status_code == 200
    assert seen() == ([begun], [case])  # what the visitor began goes along
    assert codes(c) == []  # but not the visitor's settings
    second = begin(c, "Frame")
    c.post(f"{ACCOUNT}/sign-out")
    assert seen() == ([], []) and codes(c) == []
    assert c.get(f"/api/spec/cases/{case}").status_code == 404
    assert c.get(f"{A}/setups/{begun}").status_code == 404
    third = begin(c, "Foil")  # the next person in the same browser
    c.post(f"{ACCOUNT}/sign-out")
    assert seen() == ([third], [])  # nobody was signed in: nothing is cleared
    assert sign_in(c).status_code == 200
    assert seen() == ([begun, second, third], [case])


def test_the_sign_in_ends_with_time_and_with_the_workspace(site: AccountSite) -> None:
    c = owner(site)
    for _ in range(4):  # active, so the workspace itself stays
        site.clock.now += 2.1 * 3600
        c.get(f"{A}/materials")
    assert c.get(ACCOUNT).json()["email"] is None
    c = owner(site)
    c.delete("/api/spec/session")
    assert not site.app.state.spec_accounts._signed_in


def test_the_cloud_service_needs_a_durable_store(
    site: AccountSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("K_SERVICE", "spec-web")
    secure = {"proxy_key": "k" * 40, "cookie_secure": True}
    with pytest.raises(ValueError, match="where the settings"):
        create_app(site.settings.model_copy(update=secure), site.clock)


# ------------------------------------------------------------------------------ Firestore


class FakeFirestore:
    """The few calls of the REST API that are used, with pages of two documents."""

    def __init__(self) -> None:
        self.docs: dict[str, Any] = {}
        self.down = False

    def __call__(
        self, method: str, url: str, headers: dict[str, str], raw: bytes | None
    ) -> tuple[int, bytes]:
        if "metadata.google.internal" in url:
            return 200, b'{"access_token": "t", "expires_in": 3600}'
        assert headers["Authorization"] == "Bearer t"
        if self.down:
            return 500, b"{}"
        u = urlsplit(url)
        path, query = unquote(u.path.split("/documents/")[1]), parse_qs(u.query)
        if method == "POST":
            path = f"{path}/{query['documentId'][0]}"
            if path in self.docs:
                return 409, b"{}"
        if method in ("POST", "PATCH"):
            self.docs[path] = json.loads(raw or b"")
            return 200, b"{}"
        if method == "DELETE":
            self.docs.pop(path, None)
            return 200, b"{}"
        if path in self.docs:
            return 200, json.dumps(self.docs[path]).encode()
        if "pageSize" not in query:
            return 404, b"{}"
        names = sorted(k for k in self.docs if k.rsplit("/", 1)[0] == path)
        start = int(query.get("pageToken", ["0"])[0])
        out: dict[str, Any] = {
            "documents": [{"name": f"x/{k}", **self.docs[k]} for k in names[start : start + 2]]
        }
        if start + 2 < len(names):
            out["nextPageToken"] = str(start + 2)
        return 200, json.dumps(out).encode()


def test_firestore_and_the_folder_keep_the_same(site: AccountSite, tmp_path: Path) -> None:
    c = owner(site)
    c.post(f"{A}/examples")
    rows = next(iter(site.app.state.spec_accounts._admins.values())).versions.all()
    fake = FakeFirestore()
    for d in (FirestoreDirectory(Firestore("my-project", fake)), FolderDirectory(tmp_path / "x")):
        assert [d.bind("mail", "a"), d.bind("mail", "b")] == ["a", "a"]
        store, other = d.store("a"), d.store("b")
        for r in rows:
            store.add(r)
        with pytest.raises(Conflict):
            store.add(rows[0])
        assert store.all() == rows and other.all() == []
        assert store.read("questions") == []
        store.write("questions", [{"name": "厚度"}])
        assert store.read("questions") == [{"name": "厚度"}]
        store.clear()
        assert store.all() == [] and store.read("questions") == []
    fake.down = True
    with pytest.raises(ApiError, match="HTTP 500"):
        FirestoreDirectory(Firestore("my-project", fake)).store("a").all()
