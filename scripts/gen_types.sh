#!/usr/bin/env bash
# Backend schemas -> OpenAPI -> web/lib/types.gen.ts
set -euo pipefail
cd "$(dirname "$0")/.."
PY=python3
for p in backend/.venv/bin/python backend/.venv/Scripts/python.exe .venv/bin/python .venv/Scripts/python.exe; do
  [ -x "$p" ] && PY=$p && break
done
mkdir -p web/lib
"$PY" scripts/export_openapi.py > web/openapi.json
(cd web && npx openapi-typescript openapi.json -o lib/types.gen.ts)
rm web/openapi.json
