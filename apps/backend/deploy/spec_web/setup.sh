#!/usr/bin/env bash
# One-time GCP preparation for the SPEC service. Creates cloud resources: needs Owner approval.
# Usage: setup.sh PROJECT_ID          Safe to run again; no secret value is shown.
set -euo pipefail
project="${1:?usage: setup.sh PROJECT_ID}"
region=asia-east1
runtime="spec-web-runtime@$project.iam.gserviceaccount.com"
deployer="web-api-deployer@$project.iam.gserviceaccount.com"
bucket="gs://$project-spec-source"
g() { gcloud --project="$project" --quiet "$@"; }
# A new account is not known everywhere at once.
retry() { for _ in 1 2 3 4 5; do "$@" >/dev/null && return; sleep "${RETRY_S:-10}"; done; return 1; }

g iam service-accounts describe "$runtime" >/dev/null 2>&1 ||
  g iam service-accounts create spec-web-runtime --display-name="SPEC web runtime"
if ! g secrets describe spec-web-proxy-key >/dev/null 2>&1; then
  openssl rand -hex 32 | tr -d '\n' |
    g secrets create spec-web-proxy-key --replication-policy=user-managed --locations="$region" --data-file=-
fi
# The password check values are the ones of the website's Copilot, so one password opens both.
for name in spec-web-proxy-key web-ai-access-salt-hex web-ai-access-scrypt-hex; do
  retry g secrets add-iam-policy-binding "$name" --member="serviceAccount:$runtime" \
    --role=roles/secretmanager.secretAccessor
done
retry g iam service-accounts add-iam-policy-binding "$runtime" --member="serviceAccount:$deployer" \
  --role=roles/iam.serviceAccountUser
# Uploaded build contexts; deleted after one day.
g storage buckets describe "$bucket" >/dev/null 2>&1 ||
  g storage buckets create "$bucket" --location="$region" --uniform-bucket-level-access --public-access-prevention
rule="$(mktemp)"; trap 'rm -f "$rule"' EXIT
echo '{"rule":[{"action":{"type":"Delete"},"condition":{"age":1}}]}' >"$rule"
g storage buckets update "$bucket" --lifecycle-file="$rule" --clear-soft-delete >/dev/null
g storage buckets add-iam-policy-binding "$bucket" --member="serviceAccount:$deployer" \
  --role=roles/storage.objectViewer >/dev/null
echo "ready: runtime account, proxy key, access to three secrets, source bucket"
