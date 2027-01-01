#!/usr/bin/env bash
# Local-only synthetic ERP console. Keep secrets outside the repository.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -n "${K_SERVICE:-}" ]; then echo "local only" >&2; exit 2; fi
if [ -z "${MSA_ERP_DEMO_SIM_URL:-}" ]; then
  set -a
  . "$HOME/.config/material-supply-assurance/secrets.env"
  set +a
fi
cd "$root/apps/erp-simulator"
exec uv run msa-erp-simulator
