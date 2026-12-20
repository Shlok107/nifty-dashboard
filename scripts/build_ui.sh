#!/usr/bin/env bash
# Build the web UI and copy it to where FastAPI serves it.
set -euo pipefail
cd "$(dirname "$0")/../web"
npm ci
npm run build
rm -rf ../backend/app/static_ui
cp -R out ../backend/app/static_ui
echo "UI copied to backend/app/static_ui"
