#!/usr/bin/env bash
# SPEC review as the website will use it, on this computer only: no database, no LLM call.
# The AI version replays stored model replies for its samples. Its local password is "local-demo".
# The website's dev server (http://localhost:5173/specguard) forwards /api/spec to this port.
# Usage: scripts/run_spec_web.sh [port]
#   SPEC_LIVE_USD=0.05 scripts/run_spec_web.sh [port]   PAID calls up to that total; needs Owner
#   approval. The key comes from the local secrets file and is never shown.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8770}"
if curl -fs -m 3 "http://127.0.0.1:$port/api/spec/health" 2>/dev/null | grep -q spec-assessment; then
  echo "The SPEC service is already running on port $port. Nothing to start; open http://localhost:5173/specguard"
  exit 0
fi
samples="$root/data/processed/spec-web/samples"
if [ "$root/scripts/build_spec_samples.py" -nt "$samples/samples.json" ]; then  # new or changed list
  python3 "$root/scripts/build_spec_samples.py" "$root/data/synthetic" "$samples"
fi
export MSA_SPEC_WEB_ROOT="$root/data/processed/spec-web/visitors${1:+-$1}"  # one service, one folder
export MSA_SPEC_WEB_REGISTER_FILE="$samples/ctq_register.json"
export MSA_SPEC_WEB_SAMPLES_DIR="$samples"
export MSA_SPEC_WEB_ORIGINS="${MSA_SPEC_WEB_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173}"
export MSA_SPEC_WEB_COOKIE_SECURE=false  # plain http on this computer only
export MSA_LLM_KILL_SWITCH=1
unset MSA_DATABASE_URL OPENAI_API_KEY OPENAI_PROJECT  # without a key the AI version only replays
note="AI version: replay of stored replies, no cost."
if [ -n "${SPEC_LIVE_USD:-}" ]; then
  secrets="$HOME/.config/material-supply-assurance/secrets.env"
  OPENAI_API_KEY="$(set -a; . "$secrets" >/dev/null; printf %s "${OPENAI_API_KEY:-}")"
  [ -n "$OPENAI_API_KEY" ] || { echo "no OPENAI_API_KEY in the local secrets file"; exit 1; }
  export OPENAI_API_KEY MSA_LLM_KILL_SWITCH=0
  export MSA_SPEC_AI_TOTAL_USD="$SPEC_LIVE_USD" MSA_SPEC_AI_DAILY_USD="$SPEC_LIVE_USD"
  note="AI version: LIVE, paid calls up to US\$$SPEC_LIVE_USD in total."
fi
export MSA_SPEC_AI_ENABLED=true
export MSA_SPEC_AI_LEDGER="$root/data/processed/spec-web/ai-ledger${SPEC_LIVE_USD:+-live}.sqlite3"
export MSA_SPEC_AI_PASSWORD_SALT_HEX="6c6f63616c2d64656d6f2d73616c7421"
MSA_SPEC_AI_PASSWORD_SCRYPT_HEX="$(python3 -c 'import hashlib, os
salt = bytes.fromhex(os.environ["MSA_SPEC_AI_PASSWORD_SALT_HEX"])
print(hashlib.scrypt(b"local-demo", salt=salt, n=2**14, r=8, p=1, dklen=32).hex())')"
export MSA_SPEC_AI_PASSWORD_SCRYPT_HEX
echo "$note Local password: local-demo"
cd "$root/apps/backend"
exec uv run --no-sync uvicorn --factory msa_backend.spec_web:create_app --host 127.0.0.1 --port "$port"
