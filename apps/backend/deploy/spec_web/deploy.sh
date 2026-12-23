#!/usr/bin/env bash
# Build and deploy the committed SPEC service. Billable and public: needs Owner approval each time.
# Usage: deploy.sh PROJECT_ID
set -euo pipefail
project="${1:?usage: deploy.sh PROJECT_ID}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
"$here/stage.sh" "$work/context"
gcloud --project="$project" builds submit "$work/context" --config="$work/context/cloudbuild.yaml" \
  --gcs-source-staging-dir="gs://$project-spec-source/source" \
  --substitutions="_COMMIT=$(cat "$work/context/COMMIT")"
gcloud --project="$project" run services describe spec-web --region=asia-east1 --format='value(status.url)'
