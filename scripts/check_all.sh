#!/usr/bin/env bash
# Run the same offline checks as CI for every Python component, locally.
# Usage: scripts/check_all.sh            (all components)
#        scripts/check_all.sh packages/llm-gateway
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
components=("$@")
if [ ${#components[@]} -eq 0 ]; then
  components=(packages/domain-contracts packages/logistics-contracts packages/followup-contracts packages/llm-gateway packages/synthetic-data modules/eta_prediction modules/shortage_risk modules/spec_compliance modules/event_intelligence modules/action_recommendation modules/order_followup apps/backend apps/erp-simulator services/logistics-collector services/erp-pipeline)
fi
uv run --no-project --python 3.12 python "$root/scripts/check_llm_imports.py" "$root"
for c in "${components[@]}"; do
  echo "== $c"
  (
    cd "$root/$c"
    uv sync --locked --python 3.12 -q
    uv run ruff check . && uv run ruff format --check .
    uv run mypy src tests
    MSA_LLM_KILL_SWITCH=1 uv run pytest -q
  )
done
