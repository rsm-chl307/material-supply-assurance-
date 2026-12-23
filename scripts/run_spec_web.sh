#!/usr/bin/env bash
# SPEC review as the website will use it, on this computer only: no database, no LLM.
# The website's dev server (http://localhost:5173/specguard) forwards /api/spec to this port.
# Usage: scripts/run_spec_web.sh [port]
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8770}"
if curl -fs -m 3 "http://127.0.0.1:$port/api/spec/health" 2>/dev/null | grep -q spec-assessment; then
  echo "The SPEC service is already running on port $port. Nothing to start; open http://localhost:5173/specguard"
  exit 0
fi
samples="$root/data/processed/spec-web/samples"
if [ ! -f "$samples/samples.json" ]; then
  python3 "$root/scripts/build_spec_samples.py" "$root/data/synthetic/spec-corpus-v3-small-3.2.0" "$samples"
fi
export MSA_SPEC_WEB_ROOT="$root/data/processed/spec-web/visitors"
export MSA_SPEC_WEB_REGISTER_FILE="$samples/ctq_register.json"
export MSA_SPEC_WEB_SAMPLES_DIR="$samples"
export MSA_SPEC_WEB_ORIGINS="${MSA_SPEC_WEB_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173}"
export MSA_SPEC_WEB_COOKIE_SECURE=false  # plain http on this computer only
export MSA_LLM_KILL_SWITCH=1
unset MSA_DATABASE_URL
cd "$root/apps/backend"
exec uv run --no-sync uvicorn --factory msa_backend.spec_web:create_app --host 127.0.0.1 --port "$port"
