#!/usr/bin/env python3
"""Security and load check of a running SPEC service (stage 30). No paid call, only sample files.

    SPEC_PROXY_KEY=... python3 scripts/accept_spec_web.py URL --origin https://site [--direct]

--direct: URL is the service itself (the key is sent). Without it, URL is the website, whose proxy
adds the key. --live: the AI version must be ready to call the model; this script still makes no
paid call. Set SPEC_AI_PASSWORD to check the AI version as well. Exit status 1 if a check fails.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from typing import Any

results: list[tuple[bool, str, str]] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append((ok, name, str(detail)))
    print("PASS" if ok else "FAIL", name, detail, flush=True)


def open_after_lookup(http: urllib.request.OpenerDirector, req: urllib.request.Request) -> Any:
    """Try again only if the address could not be looked up: then nothing has been sent yet."""
    for wait in (1, 2, 4, 8):
        try:
            return http.open(req, timeout=110)
        except urllib.error.URLError as e:
            if not isinstance(e.reason, socket.gaierror):
                raise
            time.sleep(wait)
    return http.open(req, timeout=110)


class Visitor:
    def __init__(self, base: str, origin: str, key: str = "", client: str = "203.0.113.1") -> None:
        self.base = base.rstrip("/") + "/api/spec"
        # The service marks its cookie Secure; for a local http address it is sent by hand.
        self.jar = CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.headers = {"Origin": origin, "User-Agent": "spec-accept/1"}
        if key:
            self.headers |= {"X-Spec-Proxy-Key": key, "X-Spec-Client": client}

    def call(self, method: str, path: str, body: Any = None, **headers: str) -> tuple[int, Any]:
        raw = (
            body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
        )
        kind = "application/octet-stream" if isinstance(body, bytes) else "application/json"
        head = {**self.headers, "Content-Type": kind, **headers}
        cookies = "; ".join(f"{c.name}={c.value}" for c in self.jar)
        if cookies:
            head.setdefault("Cookie", cookies)
        req = urllib.request.Request(self.base + path, method=method, data=raw, headers=head)
        try:
            with open_after_lookup(self.http, req) as r:
                self.last, status, data = r.headers, r.status, r.read()
        except urllib.error.HTTPError as e:
            self.last, status, data = e.headers, e.code, e.read()
        try:
            return status, json.loads(data)
        except ValueError:
            return status, data

    def start(self) -> int:
        status, body = self.call("GET", "/session")
        self.first = self.last  # sets the cookie
        if status == 200:
            self.headers["X-CSRF-Token"] = body["csrf_token"]
            # With accounts everybody starts blank; the examples bring materials and samples.
            if not self.call("GET", "/config")[1]["samples"]:
                self.call("POST", "/admin/examples", {})
        return status

    def sample(self, sample_id: str) -> tuple[float, int, dict[str, Any]]:
        begun = time.monotonic()
        status, c = self.call("POST", f"/samples/{sample_id}?actor=Check")
        if status == 201:
            ask = {"actor": "Check", "expected_seq": c["seq"], **c["suggested"]}
            status, c = self.call("POST", f"/cases/{c['case_id']}/material", ask)
        return time.monotonic() - begun, status, c


def code(answer: tuple[int, Any]) -> tuple[int, str]:
    status, body = answer
    return status, body.get("error", {}).get("code", "") if isinstance(body, dict) else ""


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("--origin", required=True)
    p.add_argument("--direct", action="store_true")
    p.add_argument("--live", action="store_true", help="the AI version is meant to be live")
    p.add_argument("--design", choices=("text", "fields"), help="the AI design that must be active")
    p.add_argument("--visitors", type=int, default=5, help="visitors at the same time")
    a = p.parse_args()
    key = os.environ.get("SPEC_PROXY_KEY", "") if a.direct else ""

    def visitor(n: int = 1) -> Visitor:
        return Visitor(a.url, a.origin, key, f"203.0.113.{n}")

    begun = time.monotonic()
    v = visitor()
    check("health", v.call("GET", "/health")[0] == 200, f"{time.monotonic() - begun:.1f} s")
    if a.direct:
        for wrong in ("", "x" * 64):
            got = code(Visitor(a.url, a.origin, wrong).call("GET", "/session"))
            check("caller who is not the website is refused", got == (403, "website_only"), got)
    check("no workspace, no data", code(v.call("GET", "/cases")) == (401, "session_required"))
    check("session", v.start() == 200)
    cookie = v.first.get("Set-Cookie", "")
    flags = ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/spec")
    check("cookie is protected", all(f in cookie for f in flags))
    want = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Cache-Control": "no-store",
    }
    check("security headers", all(v.first.get(k) == x for k, x in want.items()))
    samples = v.call("GET", "/config")[1]["samples"]
    check("10 samples", len(samples) == 10, len(samples))
    up = "/cases?filename=a.csv&actor=Check"
    got = code(v.call("POST", up, b"a,b\n1,2\n", Origin="https://evil.example"))
    check("other website is refused", got == (403, "origin_not_allowed"), got)
    got = code(v.call("POST", up, b"a,b\n1,2\n", **{"X-CSRF-Token": "wrong"}))
    check("forged request is refused", got == (403, "csrf_failed"), got)
    got = code(v.call("POST", "/cases?filename=a.pdf&actor=Check", b"MZ not a pdf"))
    check(
        "false file type is refused", got == (415, "content_mismatch") or got[0] in (415, 422), got
    )
    got = code(
        v.call("POST", "/cases?filename=a.pdf&actor=Check", b"%PDF-1.7\n" + b"0" * 11 * 2**20)
    )
    check("file over 10 MB is refused", got[0] == 413, got)
    took, status, case = v.sample("glass-quality-spec")
    check("sample is assessed", status == 200 and len(case["findings"]) == 12, f"{took:.1f} s")
    other = visitor(2)
    other.start()
    got = code(other.call("GET", f"/cases/{case['case_id']}"))
    check("visitors cannot see each other", got == (404, "case_not_found"), got)
    page = next(iter(case["images"].values()))["src"].split("/api/spec")[1]
    status, image = v.call("GET", page)
    check("page image", status == 200 and image[:4] == b"\x89PNG", f"{len(image) // 1024} KB")

    ai = v.call("GET", "/ai")[1]
    if a.live:  # "available" also needs a readable spend ledger
        check("AI is live and the ledger is readable", ai["mode"] == "live" and ai["available"])
    else:
        check("AI never calls a provider", ai["mode"] in ("replay", None), ai["mode"])
    if a.design:
        check("AI design", ai.get("design") == a.design, ai.get("design"))
    got = code(v.call("GET", f"/cases/{case['case_id']}/ai"))
    check("AI is locked without the password", got[1] in ("ai_locked", "ai_not_configured"), got)
    password = os.environ.get("SPEC_AI_PASSWORD", "")
    if password and a.live:  # no run: it would cost money
        status, _ = v.call("POST", "/ai/unlock", {"password": password})
        check("password opens the AI", status == 200)
    elif password:
        got = code(v.call("POST", "/ai/unlock", {"password": "wrong"}))
        check("wrong password is refused", got == (401, "ai_wrong_password"), got)
        check(
            "password opens the AI", v.call("POST", "/ai/unlock", {"password": password})[0] == 200
        )
        _, _, case = v.sample("frame-standard")
        ask = {"actor": "Check", "expected_seq": case["seq"]}
        status, reply = v.call("POST", f"/cases/{case['case_id']}/ai", ask)
        ok = status == 200 and reply["source"] == "STORE" and reply["usd"] == 0
        check("AI replays a stored reply at no cost", ok, status)

    crowd = [visitor(10 + n) for n in range(a.visitors)]
    ids = [s["id"] for s in samples]
    ids.sort(key=lambda i: i != "cell-catalogue")  # the largest one first, for everyone

    def busy(n: int) -> list[tuple[float, int]]:
        crowd[n].start()
        picks = [ids[0], *ids[1 + n : 4 + n]]
        return [crowd[n].sample(i)[:2] for i in picks]

    begun = time.monotonic()
    with ThreadPoolExecutor(a.visitors) as pool:
        done = [x for part in pool.map(busy, range(a.visitors)) for x in part]
    slow = max(t for t, _ in done)
    detail = f"{len(done)} documents, slowest {slow:.1f} s, total {time.monotonic() - begun:.1f} s"
    check(f"{a.visitors} visitors at once", all(s == 200 for _, s in done) and slow < 60, detail)
    for c in (v, other, *crowd):
        c.call("DELETE", "/session")
    check("workspace is deleted", code(v.call("GET", "/cases")) == (401, "session_required"))
    failed = [name for ok, name, _ in results if not ok]
    print(f"{len(results) - len(failed)} of {len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
