#!/usr/bin/env bash
# Acceptance check of the deployed service. The proxy key is read into memory and never shown.
# Usage: check.sh PROJECT_ID [live] [text]     live: the AI version must be ready; still no paid call
#   text: the service was deployed with the first design of the AI version (deploy.sh)
set -euo pipefail
project="${1:?usage: check.sh PROJECT_ID [live] [text]}"; shift
design=fields; live=
for word in "$@"; do
  case "$word" in live) live=--live ;; text) design=text ;; *) echo "unknown word: $word" >&2; exit 2 ;; esac
done
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/accept_spec_web.py"
[ -f "$script" ] || script="$here/../../../../scripts/accept_spec_web.py"
url="$(gcloud --project="$project" run services describe spec-web --region=asia-east1 --format='value(status.url)')"
SPEC_PROXY_KEY="$(gcloud --project="$project" secrets versions access latest --secret=spec-web-proxy-key)"
export SPEC_PROXY_KEY
echo "service: $url"
python3 "$script" "$url" --direct --origin https://operations-intelligence.pages.dev $live --design "$design"
