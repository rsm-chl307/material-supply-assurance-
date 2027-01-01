#!/usr/bin/env bash
# Supplier follow-up on this computer only (ADR-071): no AI call, no mail, SYNTHETIC examples.
# Usage: scripts/run_followup.sh [port]     data: data/processed/followup/ (not in Git)
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8780}"
export MSA_LLM_KILL_SWITCH=1
export MSA_FOLLOWUP_ROOT="${MSA_FOLLOWUP_ROOT:-$root/data/processed/followup}"
export MSA_FOLLOWUP_DEMO="${MSA_FOLLOWUP_DEMO:-$root/data/synthetic/followup-month}"
export MSA_FOLLOWUP_ORIGINS="${MSA_FOLLOWUP_ORIGINS:-http://localhost:5181,http://127.0.0.1:5181}"
# The data come from the simulated ERP (msa_erp_demo, ADR-072) when PostgreSQL runs, else from files.
secrets="$HOME/.config/material-supply-assurance/secrets.env"
if [ -f "$secrets" ] && (: </dev/tcp/127.0.0.1/5432) 2>/dev/null; then
  MSA_ERP_DEMO_MART_URL="$(set -a; . "$secrets" >/dev/null 2>&1; printf %s "${MSA_ERP_DEMO_MART_URL:-}")"
  export MSA_ERP_DEMO_MART_URL
  echo "Source: ERP pipeline (msa_erp_demo)."
else
  echo "Source: files. PostgreSQL is not running (pg_ctlcluster 17 main start)."
fi
cd "$root/apps/backend"
exec uv run --no-sync uvicorn --factory msa_backend.followup.app:create_local_app --host 127.0.0.1 --port "$port"
