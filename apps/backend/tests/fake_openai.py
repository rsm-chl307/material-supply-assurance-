"""A local stand-in for the model service: no network, no key, no cost.

It understands one kind of sentence, "... has <limit or number> <item name>", and answers
NOT_STATED for every other item. For a manual walk-through: python tests/fake_openai.py [port]
"""

from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

SENTENCE = re.compile(r"has ((?:min\. |max\. |typically |)[\d.]+ \S+) ([^.]+)\.")


def answer(payload: dict[str, Any]) -> dict[str, Any]:
    text = payload["input"][0]["content"][0]["text"]
    task = json.loads(text.split("Task:\n", 1)[1].split("\n\n<<<DOCUMENT", 1)[0])
    rows = [json.loads(x) for x in text.splitlines() if x.startswith('{"') and '"cells"' in x]
    items = []
    for item in task["items"]:
        out = {"item_id": item["id"], "answer": "NOT_STATED"}
        out |= dict.fromkeys(("role", "value_text", "quote", "row_id"))
        for row in rows:
            cell = " ".join(row["cells"])
            m = SENTENCE.search(cell)
            if m and m[2].casefold() in {n.casefold() for n in item["names"]}:
                out |= {"answer": "STATED", "role": "GUARANTEE", "value_text": m[1]}
                out |= {"quote": cell, "row_id": row["id"]}
        items.append(out)
    return {"items": items}


def answer_fields(payload: dict[str, Any], says: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The second design (ADR-058): ``says`` holds the answer per item, with the words of its row
    in ``row``; every other item is not stated."""
    text = payload["input"][0]["content"][0]["text"]
    task = json.loads(text.split("Task:\n", 1)[1].split("\n\n<<<DOCUMENT", 1)[0])
    rows = [x for x in text.splitlines() if x.startswith('{"') and '"cells"' in x]
    names = ("kind", "row_id", "values", "name_text", "limit_text", "unit_text", "unit_code")
    items = []
    for item in task["items"]:
        out = {"item_id": item["id"], "answer": "NOT_STATED"}
        out |= dict.fromkeys((*names, "worth", "worth_text", "condition_text"))
        if own := dict(says.get(item["id"], {})):
            words = own.pop("row")
            out |= {"answer": "STATED", "worth": "GUARANTEE", **own}
            out["row_id"] = json.loads(next(r for r in rows if words in r))["id"]
        items.append(out)
    return {"statements": [], "items": items}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.fail: tuple[int, str] | None = None
        self.setup: dict[str, Any] = {"material_en": "", "material_zh": "", "items": []}
        self.says: dict[str, dict[str, Any]] | None = None  # answers of the second design
        self.blank = 0  # so many next answers name the passage but leave the value out
        super().__init__(("127.0.0.1", port), Handler)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/v1"


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_POST(self) -> None:
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.payloads.append(payload)
        status = 200
        body: dict[str, Any]
        if self.server.fail:
            status, code = self.server.fail
            body = {"error": {"code": code}}
        else:
            if payload["text"]["format"]["name"] == "material_setup":
                reply = {**self.server.setup, "items": list(self.server.setup["items"])}
            elif self.server.says is not None:
                reply = answer_fields(payload, self.server.says)
            else:
                reply = answer(payload)
            if self.server.blank > 0:
                self.server.blank -= 1
                for item in reply["items"]:
                    item["value_text"] = None
            part = {"type": "output_text", "text": json.dumps(reply)}
            body = {
                "id": "resp_fake",
                "status": "completed",
                "output": [{"type": "message", "content": [part]}],
                "usage": {"input_tokens": 2000, "output_tokens": 300},
            }
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_: object) -> None: ...


if __name__ == "__main__":
    Server(int(sys.argv[1]) if len(sys.argv) > 1 else 8771).serve_forever()
