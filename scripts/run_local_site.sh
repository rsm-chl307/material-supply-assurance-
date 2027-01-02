#!/usr/bin/env bash
# The whole website on this computer: http://localhost:5181 . Ctrl+C stops all.
#   8780 supplier follow-up, 8790 ERP simulator, 8770 SpecGuard, 8000 Control Tower, 5181 the pages
# Usage: scripts/run_local_site.sh [website folder]
#   MSA_FOLLOWUP_AI=1 enables only follow-up AI (US$0.10 lifetime default).
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
site="${1:-$(dirname "$root")/SupplyChain_Control_Tower_DataCo_followup}"
api_python="$(dirname "$root")/SupplyChain_Control_Tower_DataCo/.venv-api/bin"
pages="http://localhost:5181,http://127.0.0.1:5181"  # each service accepts only these pages
sim_port="${MSA_ERP_SIM_PORT:-8790}"
for port in 8780 "$sim_port" 8770 8000 5181; do
  if (: </dev/tcp/127.0.0.1/$port) 2>/dev/null; then echo "port $port is in use already"; exit 1; fi
done
trap 'kill 0' EXIT
export MSA_LLM_KILL_SWITCH=1
"$root/scripts/run_followup.sh" 8780 &
"$root/scripts/run_erp_simulator.sh" &
MSA_SPEC_WEB_ORIGINS="$pages" SPEC_AI_DESIGN=fields "$root/scripts/run_spec_web.sh" &
(cd "$site" && WEB_ORIGINS="$pages" exec "$api_python/uvicorn" api.main:app --host 127.0.0.1 --port 8000) &
(cd "$site/web" && VITE_FOLLOWUP=1 exec node node_modules/.bin/vite --port 5181 --strictPort) &
wait
