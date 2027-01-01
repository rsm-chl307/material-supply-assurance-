"""One mail file (.eml) as plain data. The content is untrusted and only read, never executed."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

MAX_TEXT = 100_000


@dataclass
class Attachment:
    name: str
    content: bytes


@dataclass
class Mail:
    sender: str  # the address in small letters; empty when it cannot be read
    sender_name: str
    to: list[str]
    cc: list[str]
    subject: str
    body: str
    received_at: datetime | None
    attachments: list[Attachment] = field(default_factory=list)


def read_mail(content: bytes) -> Mail:
    message = BytesParser(policy=policy.default).parsebytes(content)

    # The text; a mail that has only HTML is reduced to its words.
    part = message.get_body(preferencelist=("plain", "html"))
    body = ""
    if part is not None:
        try:
            body = str(part.get_content())
        except (LookupError, UnicodeDecodeError):  # an unknown or wrong character set
            raw = part.get_payload(decode=True)
            body = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""
        if part.get_content_type() == "text/html":
            body = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>", " ", body)
            body = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)\s*>", "\n", body)
            body = html.unescape(re.sub(r"<[^>]*>", " ", body))

    attachments = []
    for item in message.iter_attachments():
        raw = item.get_payload(decode=True)
        if isinstance(raw, bytes):
            name = (item.get_filename() or "").replace("\\", "/").rsplit("/", 1)[-1]
            attachments.append(Attachment(name[:200] or "attachment", raw))

    received = None
    try:
        received = parsedate_to_datetime(str(message["date"]))
        if received.tzinfo is None:
            received = None
    except (TypeError, ValueError):
        pass

    name, address = parseaddr(str(message["from"] or ""))
    return Mail(
        sender=address.lower(),
        sender_name=name or address,
        to=[a.lower() for _, a in getaddresses([str(v) for v in message.get_all("to", [])])],
        cc=[a.lower() for _, a in getaddresses([str(v) for v in message.get_all("cc", [])])],
        subject=str(message["subject"] or "")[:500],
        body=body.replace("\r\n", "\n").strip()[:MAX_TEXT],
        received_at=received,
        attachments=attachments,
    )
