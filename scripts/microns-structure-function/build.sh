#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE_ENV="${NEUROVIZ_BUNDLE_ENV:-/var/tmp/neuroviz-browser}"
SITE="$ROOT/docs/experiments/microns-structure-function"
"$BUNDLE_ENV/node_modules/.bin/esbuild" "$SITE/app.js" --bundle --format=iife --platform=browser --target=es2020 --outfile="$SITE/app.bundle.js" --alias:three="$BUNDLE_ENV/node_modules/three/build/three.module.js" --alias:three/addons="$BUNDLE_ENV/node_modules/three/examples/jsm"
