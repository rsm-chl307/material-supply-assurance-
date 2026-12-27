#!/usr/bin/env bash
# Build and deploy the committed SPEC service. Billable and public: needs Owner approval each time.
# Usage: deploy.sh PROJECT_ID [live] [text]
#   live: the AI version calls OpenAI (paid; limits in cloudbuild.yaml). Run setup_ai.sh first.
#   Without it the AI version only shows stored replies. Stop paid calls at once, without a build:
#   gcloud run services update spec-web --region=asia-east1 --update-env-vars=MSA_LLM_KILL_SWITCH=1
#   text: keep the first design of the AI version. Needed while the published website is older than
#   this service: it does not show that a result was withdrawn (stage 30). Switch over, no build:
#   gcloud run services update spec-web --region=asia-east1 --update-env-vars=MSA_SPEC_AI_DESIGN=fields
set -euo pipefail
usage="usage: deploy.sh PROJECT_ID [live] [text]"
project="${1:?$usage}"; shift
design=fields
if [ "${*: -1}" = text ]; then design=text; set -- "${@:1:$#-1}"; fi
[ $# -le 1 ] || { echo "$usage" >&2; exit 2; }
case "${1:-}" in
  '') ai="_KILL_SWITCH=1" ;;
  live) ai="_KILL_SWITCH=0|_LIVE_SECRETS=,OPENAI_API_KEY=spec-web-openai-key:latest" ;;
  *) echo "$usage" >&2; exit 2 ;;
esac
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -d "$here/context" ]; then  # unpacked from bundle.sh, for example in Cloud Shell
  context="$here/context"
else
  work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
  context="$work/context"
  "$here/stage.sh" "$context"
fi
gcloud --project="$project" builds submit "$context" --config="$context/cloudbuild.yaml" \
  --gcs-source-staging-dir="gs://$project-spec-source/source" \
  --substitutions="^|^_COMMIT=$(cat "$context/COMMIT")|_AI_DESIGN=$design|$ai"
gcloud --project="$project" run services describe spec-web --region=asia-east1 --format='value(status.url)'
