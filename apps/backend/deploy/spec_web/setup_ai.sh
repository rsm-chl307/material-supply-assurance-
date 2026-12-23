#!/usr/bin/env bash
# One-time preparation of the live AI (stage 31). Creates a secret and a bucket: needs Owner approval.
# Usage: setup_ai.sh PROJECT_ID     Asks for the OpenAI key with hidden input. Safe to run again.
set -euo pipefail
project="${1:?usage: setup_ai.sh PROJECT_ID}"
region=asia-east1
runtime="spec-web-runtime@$project.iam.gserviceaccount.com"
bucket="gs://$project-spec-ledger"
object="$bucket/spec-ai/ledger.sqlite3"
g() { gcloud --project="$project" --quiet "$@"; }

if ! g secrets describe spec-web-openai-key >/dev/null 2>&1; then
  read -rsp "OpenAI API key of the dedicated project (hidden): " key; echo
  [[ "$key" =~ ^sk-[A-Za-z0-9_-]{20,}$ ]] || { echo "This does not look like an OpenAI key. Nothing was created."; exit 1; }
  printf %s "$key" | g secrets create spec-web-openai-key --replication-policy=user-managed \
    --locations="$region" --data-file=-
  unset key
fi
g secrets add-iam-policy-binding spec-web-openai-key --member="serviceAccount:$runtime" \
  --role=roles/secretmanager.secretAccessor >/dev/null

# The spend ledger. It holds amounts and hashed visitor numbers, no document text.
g storage buckets describe "$bucket" >/dev/null 2>&1 ||
  g storage buckets create "$bucket" --location="$region" --uniform-bucket-level-access --public-access-prevention
g storage buckets add-iam-policy-binding "$bucket" --member="serviceAccount:$runtime" \
  --role=roles/storage.objectUser >/dev/null
# Created once, empty. An existing ledger is never replaced: that would reset the limits.
if ! g storage objects describe "$object" >/dev/null 2>&1; then
  empty="$(mktemp)"; trap 'rm -f "$empty"' EXIT
  g storage cp "$empty" "$object" --if-generation-match=0
fi
echo "ready: OpenAI key as a secret, durable spend ledger. Next: ./deploy.sh $project live"
