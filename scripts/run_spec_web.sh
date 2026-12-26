#!/usr/bin/env bash
# SPEC review as the website will use it, on this computer only: no LLM call. The material settings
# (/specguard/settings, password "local-admin") need the local PostgreSQL; without it they are off.
# With SPEC_GOOGLE_CLIENT_ID and SPEC_ACCOUNT_EMAILS in the local secrets file, people sign in with
# Google instead of the administrator password, and no database is needed.
# The AI version replays stored model replies for its samples. Its local password is "local-demo".
# The website's dev server (http://localhost:5173/specguard) forwards /api/spec to this port.
# Usage: scripts/run_spec_web.sh [port]
#   SPEC_AI_DESIGN=fields: the second design of the AI version (every item, ADR-058; default: text).
#   SPEC_SAMPLES_DIR=DIR: other documents, for example of build_spec_local_demo.py; no sign-in then.
#   SPEC_LIVE_USD=0.05 scripts/run_spec_web.sh [port]   PAID calls up to that total; needs Owner
#   approval. The key comes from the local secrets file and is never shown.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8770}"
if curl -fs -m 3 "http://127.0.0.1:$port/api/spec/health" 2>/dev/null | grep -q spec-assessment; then
  echo "The SPEC service is already running on port $port. Nothing to start; open http://localhost:5173/specguard"
  exit 0
fi
samples="${SPEC_SAMPLES_DIR:-$root/data/processed/spec-web/samples}"  # another folder: local tests only
if [ -z "${SPEC_SAMPLES_DIR:-}" ] && [ "$root/scripts/build_spec_samples.py" -nt "$samples/samples.json" ]; then  # new or changed list
  python3 "$root/scripts/build_spec_samples.py" "$root/data/synthetic" "$samples"
fi
export MSA_SPEC_WEB_ROOT="$root/data/processed/spec-web/visitors${1:+-$1}"  # one service, one folder
export MSA_SPEC_WEB_REGISTER_FILE="$samples/ctq_register.json"
export MSA_SPEC_WEB_SAMPLES_DIR="$samples"
export MSA_SPEC_WEB_ORIGINS="${MSA_SPEC_WEB_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173,http://localhost:5180}"
export MSA_SPEC_WEB_COOKIE_SECURE=false  # plain http on this computer only
export MSA_LLM_KILL_SWITCH=1
secrets="$HOME/.config/material-supply-assurance/secrets.env"
hash_password() {  # password, salt in hex
  python3 -c 'import hashlib, sys
print(hashlib.scrypt(sys.argv[1].encode(), salt=bytes.fromhex(sys.argv[2]), n=2**14, r=8, p=1, dklen=32).hex())' "$1" "$2"
}
settings="Material settings: off (local PostgreSQL is not running)."
from_secrets() { (set -a; . "$secrets" >/dev/null 2>&1; printf %s "${!1:-}"); }
if [ -n "${SPEC_SAMPLES_DIR:-}" ]; then
  settings="Material settings: off (own folder of documents)."
  export MSA_SPEC_WEB_MAX_DOCUMENTS=20
elif [ -f "$secrets" ] && [ -n "$(from_secrets SPEC_GOOGLE_CLIENT_ID)" ]; then
  # Sign in with Google (stage M4); the settings of the account stay on this computer.
  MSA_SPEC_WEB_GOOGLE_CLIENT_ID="$(from_secrets SPEC_GOOGLE_CLIENT_ID)"
  MSA_SPEC_WEB_ACCOUNT_EMAILS="$(from_secrets SPEC_ACCOUNT_EMAILS)"
  export MSA_SPEC_WEB_GOOGLE_CLIENT_ID MSA_SPEC_WEB_ACCOUNT_EMAILS
  export MSA_SPEC_WEB_ACCOUNT_STORE="$root/data/processed/spec-web/accounts"
  settings="Material settings: everybody has their own; sign in with Google to keep them."
elif [ -f "$secrets" ] && (: </dev/tcp/127.0.0.1/5432) 2>/dev/null; then
  MSA_SPEC_WEB_ADMIN_DATABASE_URL="$(set -a; . "$secrets" >/dev/null; printf %s "${MSA_DATABASE_URL:-}")"
  export MSA_SPEC_WEB_ADMIN_DATABASE_URL
  export MSA_SPEC_WEB_ADMIN_PASSWORD_SALT_HEX="6c6f63616c2d61646d696e2d73616c74"
  MSA_SPEC_WEB_ADMIN_PASSWORD_SCRYPT_HEX="$(hash_password local-admin "$MSA_SPEC_WEB_ADMIN_PASSWORD_SALT_HEX")"
  export MSA_SPEC_WEB_ADMIN_PASSWORD_SCRYPT_HEX
  settings="Material settings: on. Local administrator password: local-admin"
fi
unset MSA_DATABASE_URL OPENAI_API_KEY OPENAI_PROJECT  # without a key the AI version only replays
note="AI version: replay of stored replies, no cost."
if [ -n "${SPEC_LIVE_USD:-}" ]; then
  OPENAI_API_KEY="$(set -a; . "$secrets" >/dev/null; printf %s "${OPENAI_API_KEY:-}")"
  [ -n "$OPENAI_API_KEY" ] || { echo "no OPENAI_API_KEY in the local secrets file"; exit 1; }
  export OPENAI_API_KEY MSA_LLM_KILL_SWITCH=0
  export MSA_SPEC_AI_TOTAL_USD="$SPEC_LIVE_USD" MSA_SPEC_AI_DAILY_USD="$SPEC_LIVE_USD"
  note="AI version: LIVE, paid calls up to US\$$SPEC_LIVE_USD in total."
fi
export MSA_SPEC_AI_ENABLED=true
export MSA_SPEC_AI_DESIGN="${SPEC_AI_DESIGN:-text}"
export MSA_SPEC_AI_LEDGER="$root/data/processed/spec-web/ai-ledger${SPEC_LIVE_USD:+-live}.sqlite3"
export MSA_SPEC_AI_PASSWORD_SALT_HEX="6c6f63616c2d64656d6f2d73616c7421"
MSA_SPEC_AI_PASSWORD_SCRYPT_HEX="$(hash_password local-demo "$MSA_SPEC_AI_PASSWORD_SALT_HEX")"
export MSA_SPEC_AI_PASSWORD_SCRYPT_HEX
echo "$note Local password: local-demo"
echo "$settings"
cd "$root/apps/backend"
exec uv run --no-sync uvicorn --factory msa_backend.spec_web:create_app --host 127.0.0.1 --port "$port"
