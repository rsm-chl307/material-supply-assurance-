#!/usr/bin/env bash
# Supplier follow-up on this computer only (ADR-071): SYNTHETIC examples, local outbox.
# Usage: scripts/run_followup.sh [port]     AI: MSA_FOLLOWUP_AI=1 scripts/run_followup.sh
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8780}"
export MSA_LLM_KILL_SWITCH=1
if [ "${MSA_FOLLOWUP_AI:-0}" = 1 ]; then
  secrets="$HOME/.config/material-supply-assurance/secrets.env"
  if [ ! -f "$secrets" ]; then echo "Follow-up AI needs the local secrets file" >&2; exit 1; fi
  OPENAI_API_KEY="$(unset OPENAI_API_KEY; . "$secrets" >/dev/null 2>&1; printf %s "${OPENAI_API_KEY:-}")"
  OPENAI_PROJECT="$(unset OPENAI_PROJECT; . "$secrets" >/dev/null 2>&1; printf %s "${OPENAI_PROJECT:-}")"
  if [ -z "$OPENAI_API_KEY" ]; then echo "Follow-up AI needs OPENAI_API_KEY" >&2; exit 1; fi
  export OPENAI_API_KEY OPENAI_PROJECT
  export MSA_FOLLOWUP_AI_TOTAL_USD="${MSA_FOLLOWUP_AI_TOTAL_USD:-0.10}"
  export MSA_LLM_KILL_SWITCH=0
fi
export MSA_FOLLOWUP_ROOT="${MSA_FOLLOWUP_ROOT:-$root/data/processed/followup}"
export MSA_FOLLOWUP_DEMO="${MSA_FOLLOWUP_DEMO:-$root/data/synthetic/followup-month}"
export MSA_FOLLOWUP_ORIGINS="${MSA_FOLLOWUP_ORIGINS:-http://localhost:5181,http://127.0.0.1:5181}"
# The test mailbox (ADR-076): a folder of .eml files; mails that are "sent" stay on this computer.
samples="$root/data/processed/spec-web/samples"
export MSA_FOLLOWUP_MAIL="${MSA_FOLLOWUP_MAIL:-$root/data/synthetic/mail-demo}"
export MSA_FOLLOWUP_REGISTER="${MSA_FOLLOWUP_REGISTER:-$samples/ctq_register.json}"
if [ ! -d "$MSA_FOLLOWUP_MAIL" ] && [ -f "$samples/samples.json" ]; then
  python3 "$root/scripts/build_mail_demo.py" "$samples" "$MSA_FOLLOWUP_MAIL"
fi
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
