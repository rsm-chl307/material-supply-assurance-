#!/usr/bin/env bash
# Report which secret variables are set, WITHOUT printing any value (AGENTS.md §7).
# Usage: scripts/secrets_status.sh [path-to-secrets.env]
set -euo pipefail
FILE="${1:-$HOME/.config/material-supply-assurance/secrets.env}"
if [[ ! -f "$FILE" ]]; then echo "secrets file not found: $FILE"; exit 1; fi
case "$(realpath "$FILE")" in
  "$(git rev-parse --show-toplevel 2>/dev/null || echo /nonexistent)"/*)
    echo "ERROR: secrets file is inside the repository; move it out (AGENTS.md §7)"; exit 2 ;;
esac
MODE=$(stat -c '%a' "$FILE")
[[ "$MODE" == "600" ]] || echo "WARNING: $FILE has mode $MODE; expected 600 (chmod 600 '$FILE')"
for VAR in OPENAI_API_KEY OPENAI_PROJECT MSA_LLM_KILL_SWITCH MSA_SPEC_AI_PASSWORD_SCRYPT_HEX MSA_DATABASE_URL MSA_MIGRATOR_DATABASE_URL MSA_INDEXER_DATABASE_URL; do
  VALUE=$(grep -E "^${VAR}=" "$FILE" | tail -1 | cut -d= -f2- || true)
  if [[ -z "$VALUE" ]]; then STATE="UNSET"; else STATE="SET"; fi
  if [[ "$VAR" == "MSA_LLM_KILL_SWITCH" && -n "$VALUE" ]]; then
    [[ "$VALUE" == "0" ]] && STATE="SET (0 = live calls ALLOWED)" || STATE="SET (live calls refused)"
  fi
  printf '%-32s %s\n' "$VAR" "$STATE"
done
