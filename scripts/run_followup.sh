#!/usr/bin/env bash
# Supplier follow-up on this computer only (ADR-071): no AI call, no mail, SYNTHETIC examples.
# Usage: scripts/run_followup.sh [port]     data: data/processed/followup/ (not in Git)
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8780}"
export MSA_LLM_KILL_SWITCH=1
export MSA_FOLLOWUP_ROOT="${MSA_FOLLOWUP_ROOT:-$root/data/processed/followup}"
export MSA_FOLLOWUP_DEMO="${MSA_FOLLOWUP_DEMO:-$root/data/synthetic/followup-demo}"
export MSA_FOLLOWUP_ORIGINS="${MSA_FOLLOWUP_ORIGINS:-http://localhost:5181,http://127.0.0.1:5181}"
cd "$root/apps/backend"
exec uv run --no-sync uvicorn --factory msa_backend.followup.app:create_local_app --host 127.0.0.1 --port "$port"
