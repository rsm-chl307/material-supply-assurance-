#!/usr/bin/env bash
# One file for Cloud Shell: build context and scripts. It holds no secret.
# Usage: bundle.sh OUT.tar.gz
set -euo pipefail
out="$(realpath -m "${1:?usage: bundle.sh OUT.tar.gz}")"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
mkdir "$work/spec-web"
"$here/stage.sh" "$work/spec-web/context"
cp "$here/setup.sh" "$here/setup_ai.sh" "$here/setup_accounts.sh" "$here/deploy.sh" "$here/check.sh" "$here/../../../../scripts/accept_spec_web.py" "$work/spec-web/"
tar -czf "$out" -C "$work" spec-web
echo "written: $out ($(du -h "$out" | cut -f1))"
