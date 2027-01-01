"""The mails of suppliers and colleagues: reading, sorting and the drafts that follow (ADR-076)."""

from order_followup.mail.drafts import Draft, SpecItem, spec_drafts
from order_followup.mail.message import Attachment, Mail, read_mail
from order_followup.mail.sort import genre_of, materials_named, products_named

__all__ = [
    "Attachment",
    "Draft",
    "Mail",
    "SpecItem",
    "genre_of",
    "materials_named",
    "products_named",
    "read_mail",
    "spec_drafts",
]
