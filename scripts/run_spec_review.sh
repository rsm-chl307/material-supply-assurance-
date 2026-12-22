#!/usr/bin/env bash
# Local SPEC review: page and API on this computer only (MVP steps 7-8). No database, no LLM.
# Usage: scripts/run_spec_review.sh [port]
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8765}"
export MSA_SPEC_DATA_DIR="${MSA_SPEC_DATA_DIR:-$root/data/processed/spec-review}"
export MSA_SPEC_REGISTER="${MSA_SPEC_REGISTER:-$root/packages/synthetic-data/src/synthetic_data/spec_v3/ctq_register.json}"
export MSA_SPEC_PAGE_DIR="$root/apps/frontend/spec-review"
export MSA_LLM_KILL_SWITCH=1
unset MSA_DATABASE_URL
echo "Open http://localhost:$port/spec-review/  (Ctrl+C stops it)"
cd "$root/apps/backend"
exec uv run uvicorn msa_backend.app:app --host 127.0.0.1 --port "$port"
