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
# Stage beside the dependency directory so generated comments contain only
# portable module labels, never absolute workstation/cache paths.
STAGE="${MICRONS_BUILD_STAGE:-$(dirname "$BUNDLE_ENV")/microns-build-neutral}"
mkdir -p "$STAGE"
cp "$ROOT/app.js" "$ROOT/swc-loader.js" "$ROOT/packed-data.js" "$ROOT/zip-reader.js" "$STAGE/"
ln -sfn "$BUNDLE_ENV/node_modules" "$STAGE/node_modules"
cd "$STAGE"
./node_modules/.bin/esbuild app.js --bundle --format=iife --platform=browser --target=es2020 --outfile=app.bundle.js
cp app.bundle.js "$ROOT/app.bundle.js"
