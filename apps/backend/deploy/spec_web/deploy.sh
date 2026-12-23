#!/usr/bin/env bash
# Build and deploy the committed SPEC service. Billable and public: needs Owner approval each time.
# Usage: deploy.sh PROJECT_ID
set -euo pipefail
project="${1:?usage: deploy.sh PROJECT_ID}"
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
  --substitutions="_COMMIT=$(cat "$context/COMMIT")"
gcloud --project="$project" run services describe spec-web --region=asia-east1 --format='value(status.url)'
