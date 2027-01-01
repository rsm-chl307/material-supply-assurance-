"""The test mailbox: a folder of .eml files on this computer. Nothing leaves it (ADR-076).

    contacts.json     the address book
    inbox/*.eml       received mails
    (sent mails are written into the store of the service, not into this folder)

A real mailbox later needs the same three things: list, read, save a draft.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from followup_contracts import Contact
from order_followup.mail import Mail, read_mail

MAIL_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_BYTES = 25 * 1024 * 1024


class Mailbox:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def ids(self) -> list[str]:
        files = (self.folder / "inbox").glob("*.eml")
        return sorted(
            p.stem for p in files if MAIL_ID.fullmatch(p.stem) and p.stat().st_size <= MAX_BYTES
        )

    def read(self, mail_id: str) -> Mail:
        return read_mail((self.folder / "inbox" / f"{mail_id}.eml").read_bytes())

    def contacts(self) -> list[Contact]:
        rows = json.loads((self.folder / "contacts.json").read_text("utf-8"))
        return [Contact.model_validate(r) for r in rows]
