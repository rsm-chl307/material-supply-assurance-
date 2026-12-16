"""Parse documented TWPort Big5 XML snapshots without network access."""

from __future__ import annotations

import re
from dataclasses import dataclass

from defusedxml import ElementTree

_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
FIELDS = frozenset(
    {
        "PORT",
        "VISA_NO",
        "STATUS",
        "VESSEL_NO",
        "VESSEL_CNAME",
        "VESSEL_ENAME",
        "WHARF_CODE",
        "WHARF_NAME",
        "SIGNAL_DT",
        "ETA_DT",
        "ETD_DT",
        "LEAVE_DT",
        "ACT_PORT_DT",
        "SHIP_TYPE",
        "SHIP_TYPE_NAME",
        "GOAL_ARRIVAL",
        "PBG_NO",
        "PBG_NAME",
        "BEFORE_PORT",
        "NEXT_PORT",
        "CALL_SIGN",
        "IMO",
    }
)


@dataclass(frozen=True, slots=True)
class TwportRow:
    number: int
    fields: tuple[tuple[str, str], ...]

    def get(self, name: str) -> str | None:
        return next((value for key, value in self.fields if key == name), None)


def parse_snapshot(payload: bytes) -> tuple[TwportRow, ...]:
    """Decode cp950, reject malformed XML and preserve each source text value."""

    text = payload.decode("cp950")
    root = ElementTree.fromstring(_XML_DECLARATION.sub("", text, count=1))
    if root.tag != "OPEN_DATA":
        raise ValueError("TWPort root must be OPEN_DATA")
    rows = root.findall("./SHIPS/SHIP")
    if not rows:
        raise ValueError("TWPort snapshot has no SHIPS/SHIP rows")
    output: list[TwportRow] = []
    for number, node in enumerate(rows, start=1):
        fields = tuple((child.tag, child.text or "") for child in node)
        names = [name for name, _ in fields]
        if len(names) != len(set(names)) or any(name not in FIELDS for name in names):
            raise ValueError(f"TWPort row {number} has duplicate or unknown fields")
        output.append(TwportRow(number, fields))
    return tuple(output)
