#!/usr/bin/env python3
"""Set the password of the AI-assisted SPEC version. Only a salted scrypt check value is stored.

Usage: python3 scripts/set_ai_password.py      (the input is hidden)
Writes MSA_SPEC_AI_PASSWORD_SALT_HEX and MSA_SPEC_AI_PASSWORD_SCRYPT_HEX to the local secrets
file outside the repository. The password itself is stored nowhere: keep it yourself.
"""

from __future__ import annotations

import getpass
import hashlib
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path

FILE = Path.home() / ".config/material-supply-assurance/secrets.env"


def main() -> int:
    if not FILE.is_file():
        print(f"secrets file not found: {FILE}")
        return 1
    password = getpass.getpass("New AI password (at least 12 characters, hidden): ")
    if len(password) < 12 or len(password) > 200:
        print("Use 12 to 200 characters. Nothing was changed.")
        return 1
    if password != getpass.getpass("Again: "):
        print("The two entries differ. Nothing was changed.")
        return 1
    salt = secrets.token_bytes(16)
    check = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    text = FILE.read_text("utf-8")
    for name, value in (("SALT", salt.hex()), ("SCRYPT", check.hex())):
        line = f"MSA_SPEC_AI_PASSWORD_{name}_HEX={value}"
        text, n = re.subn(rf"^MSA_SPEC_AI_PASSWORD_{name}_HEX=.*$", line, text, flags=re.M)
        if not n:
            text = text.rstrip("\n") + f"\n{line}\n"
    fd, part = tempfile.mkstemp(dir=FILE.parent)  # mode 600
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(part, FILE)
    print("The AI password is set.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
