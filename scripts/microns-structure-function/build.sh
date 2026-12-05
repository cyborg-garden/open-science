#!/usr/bin/env bash
set -euo pipefail
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -d "$TOOLS/../microns_site" ]]; then
  ROOT="$(cd "$TOOLS/.." && pwd)/microns_site"
else
  ROOT="$(cd "$TOOLS/../.." && pwd)/docs/experiments/microns-structure-function"
fi
ROOT="${MICRONS_SITE:-$ROOT}"
BUNDLE_ENV="${NEUROVIZ_BUNDLE_ENV:-${TMPDIR:-/tmp}/neuroviz-browser}"
"$BUNDLE_ENV/node_modules/.bin/esbuild" "$ROOT/app.js" --bundle --format=iife --platform=browser --target=es2020 --outfile="$ROOT/app.bundle.js" --alias:three="$BUNDLE_ENV/node_modules/three/build/three.module.js" --alias:three/addons="$BUNDLE_ENV/node_modules/three/examples/jsm"
