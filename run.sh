#!/usr/bin/env bash
# Starts the dashboard with Python only. Safe to run again at any time.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
PY=.venv/bin/python

if ! "$PY" -m pip --version >/dev/null 2>&1; then
  base=""
  for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      base=$c
      break
    fi
  done
  if [ -z "$base" ]; then
    echo "Python 3.10 or newer is needed: https://www.python.org/downloads/" >&2
    exit 1
  fi
  # Debian and Ubuntu ship Python without venv support; uv can stand in for it
  if ! "$base" -m venv .venv >/dev/null 2>&1 && ! uv venv -q --clear --seed --python "$base" .venv 2>/dev/null; then
    echo "Could not create .venv. On Debian or Ubuntu run: sudo apt install python3-venv" >&2
    exit 1
  fi
fi

# install only when the list changed, so a normal start works offline
if ! cmp -s backend/requirements.txt .venv/installed.txt; then
  "$PY" -m pip install --disable-pip-version-check -r backend/requirements.txt
  cp backend/requirements.txt .venv/installed.txt
fi
[ -f .env ] || cp .env.example .env

cd backend
exec "../$PY" -m app.main
