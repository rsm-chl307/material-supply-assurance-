#!/usr/bin/env bash
# Switch on "sign in with Google" (stage 34): Firestore database, access, settings of the service.
# Creates cloud resources: needs Owner approval. Run deploy.sh first. No build, no secret.
# Usage: setup_accounts.sh PROJECT_ID        Asks before it changes anything. Safe to run again.
#        setup_accounts.sh PROJECT_ID off    Back to the service without accounts; data is kept.
# While it is on, visitors start without samples: publish the matching website right afterwards.
set -euo pipefail
usage="usage: setup_accounts.sh PROJECT_ID [off]"
project="${1:?$usage}"
region=asia-east1
runtime="spec-web-runtime@$project.iam.gserviceaccount.com"
names=MSA_SPEC_WEB_GOOGLE_CLIENT_ID,MSA_SPEC_WEB_ACCOUNT_EMAILS,MSA_SPEC_WEB_ACCOUNT_STORE
g() { gcloud --project="$project" --quiet "$@"; }
stop() { echo "STOPPED: $*" >&2; exit 1; }
agree() { local a; read -rp "$1 [y/N] " a; [ "$a" = y ] || stop "nothing more was changed"; }

case "${2:-}" in
  '') ;;
  off)
    g run services update spec-web --region="$region" --remove-env-vars="$names"
    echo "accounts are off; the database and saved settings are kept"; exit 0 ;;
  *) echo "$usage" >&2; exit 2 ;;
esac

g run services describe spec-web --region="$region" --format='value(status.url)' >/dev/null ||
  stop "the service spec-web was not found in $project"

read -rp "Google client ID (ends in .apps.googleusercontent.com): " client
read -rp "Google account that may sign in (several: comma-separated): " emails
client="${client//[[:space:]]/}"; emails="${emails//[[:space:]]/}"
[[ "$client" =~ ^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$ ]] || stop "this is not a client ID"
[[ "$emails" =~ ^[^,@\|]+@[^,@\|]+\.[^,@\|]+(,[^,@\|]+@[^,@\|]+\.[^,@\|]+)*$ ]] || stop "this is not an e-mail address"
agree "Enable Firestore in $project, use its (default) database and switch on accounts?"

g services enable firestore.googleapis.com
# The free quota is for one database per project, so an existing one is never passed over silently.
found="$(g firestore databases list --format='csv[no-heading](name.basename(),type,locationId)')"
default="$(grep '^(default),' <<<"$found" || true)"
if [ -n "$default" ]; then
  [[ "$default" == *,FIRESTORE_NATIVE,* ]] || stop "the database is not in native mode: $default"
  echo "There is a database already: $default"
  agree "Use it? (yes if an earlier run of this script made it; otherwise ask first)"
elif [ -n "$found" ]; then
  stop "another database exists, the free quota may be in use: $found"
else
  g firestore databases create --database='(default)' --location="$region" \
    --type=firestore-native --edition=standard --delete-protection
fi
# Documents only: this role cannot create or delete a database.
# Google may change the same policy just after Firestore was enabled; then it asks to try again.
granted=
for _ in 1 2 3 4 5; do
  g projects add-iam-policy-binding "$project" --member="serviceAccount:$runtime" \
    --role=roles/datastore.user --condition=None >/dev/null && { granted=1; break; }
  sleep "${RETRY_S:-10}"
done
[ -n "$granted" ] || stop "access to the database was not given; run this script again"
g run services update spec-web --region="$region" --update-env-vars="^|^MSA_SPEC_WEB_GOOGLE_CLIENT_ID=$client|MSA_SPEC_WEB_ACCOUNT_EMAILS=$emails|MSA_SPEC_WEB_ACCOUNT_STORE=firestore:$project"
echo "ready: accounts are on. Next: ./check.sh $project live, then publish the website"
echo "undo:  ./setup_accounts.sh $project off"
