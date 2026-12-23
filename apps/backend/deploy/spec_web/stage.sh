#!/usr/bin/env bash
# Make the build context of the SPEC service: committed code plus the generated samples.
# Usage: apps/backend/deploy/spec_web/stage.sh OUT_DIR     (OUT_DIR must not exist)
set -euo pipefail
root="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
out="${1:?usage: stage.sh OUT_DIR}"
samples="$root/data/processed/spec-web/samples"
paths=(
  apps/backend/pyproject.toml apps/backend/uv.lock apps/backend/README.md apps/backend/src
  packages/domain-contracts packages/logistics-contracts packages/llm-gateway
  modules/spec_compliance modules/shortage_risk modules/action_recommendation modules/eta_prediction
)
cd "$root"
[ ! -e "$out" ] || { echo "already exists: $out"; exit 1; }
[ -f "$samples/samples.json" ] || { echo "samples missing: run scripts/build_spec_samples.py"; exit 1; }
[ -z "$(git status --porcelain -- "${paths[@]}" apps/backend/deploy)" ] || {
  echo "commit the changes first; only committed code is deployed"; exit 1; }
mkdir -p "$out/repo"
git archive HEAD "${paths[@]}" | tar -x -C "$out/repo"
find "$out/repo" -type d -name tests -prune -exec rm -r {} +
cp -r "$samples" "$out/samples"
cp apps/backend/deploy/spec_web/Dockerfile apps/backend/deploy/spec_web/cloudbuild.yaml "$out/"
chmod -R a+rX "$out"  # the service runs as another user
git rev-parse --short=12 HEAD > "$out/COMMIT"
echo "staged $(cat "$out/COMMIT") in $out ($(du -sh "$out" | cut -f1))"
