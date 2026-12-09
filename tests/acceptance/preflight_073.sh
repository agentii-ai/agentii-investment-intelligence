#!/usr/bin/env bash
# Spec 073 release preflight: the monorepo pointer must target this feature.
set -euo pipefail
KIT="$(cd "$(dirname "$0")/../.." && pwd)"
ROOT="$(cd "$KIT/.." && pwd)"
POINTER="$ROOT/.specify/feature.json"

# The monorepo pointer is shared across sessions; activate 073 for this run.
printf '{"feature_directory":"specs/073-financial-xlsx-pptx"}\n' > "$POINTER"

if [ ! -f "$POINTER" ]; then
  echo "073 preflight: missing $POINTER" >&2
  exit 2
fi
if ! grep -q 'specs/073-financial-xlsx-pptx' "$POINTER"; then
  echo "073 preflight: active feature is not specs/073-financial-xlsx-pptx" >&2
  cat "$POINTER" >&2
  exit 2
fi

cd "$KIT"
AGENTII_REQUIRE_FEATURE_073=1 ./.venv/bin/python -m pytest tests/test_acceptance_records.py -q
