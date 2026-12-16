#!/usr/bin/env bash
# Set one variable in the local secrets file WITHOUT echoing it or saving it in shell history.
# Usage: scripts/set_secret.sh OPENAI_API_KEY
# The value is read with a hidden prompt; the file stays outside the repository with mode 600.
set -euo pipefail
VAR="${1:?usage: scripts/set_secret.sh VARIABLE_NAME}"
case "$VAR" in OPENAI_API_KEY|OPENAI_PROJECT|MSA_DATABASE_URL|MSA_MIGRATOR_DATABASE_URL|MSA_INDEXER_DATABASE_URL) ;; *)
  echo "refused: $VAR is not a known secret variable (see .env.example)"; exit 2 ;; esac
FILE="$HOME/.config/material-supply-assurance/secrets.env"
[[ -f "$FILE" ]] || { echo "secrets file not found: $FILE"; exit 1; }
read -rsp "$VAR (input hidden): " MSA_SECRET_INPUT; echo
[[ -n "$MSA_SECRET_INPUT" ]] || { echo "empty value; nothing changed"; exit 1; }
MSA_SECRET_INPUT="$MSA_SECRET_INPUT" MSA_SECRET_VAR="$VAR" MSA_SECRET_FILE="$FILE" python3 - <<'PY'
import os, pathlib, re
p = pathlib.Path(os.environ["MSA_SECRET_FILE"]); var = os.environ["MSA_SECRET_VAR"]
val = os.environ["MSA_SECRET_INPUT"].strip()
s = p.read_text()
line = f"{var}={val}"
s, n = re.subn(rf"^{re.escape(var)}=.*$", lambda _m: line, s, flags=re.M)
if n == 0:
    s = s.rstrip("\n") + "\n" + line + "\n"
p.write_text(s); p.chmod(0o600)
PY
unset MSA_SECRET_INPUT
echo "$VAR updated."
"$(dirname "$0")/secrets_status.sh" "$FILE"
