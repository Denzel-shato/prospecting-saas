#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export PROSPECTR_PILOT="${PROSPECTR_PILOT:-$HOME/Desktop/prospecting-saas/pilot}"
if [[ ! -f "$PROSPECTR_PILOT/.env" ]]; then
  echo "Missing Gmail configuration in $PROSPECTR_PILOT. Set PROSPECTR_PILOT to your original pilot directory."
  exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Python 3.11+ required")'
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
if [[ ! -f .venv/prospectr-ready || requirements.txt -nt .venv/prospectr-ready ]]; then
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/prospectr-ready
fi
if [[ ! -f dist/index.html || -n "$(find src package.json package-lock.json index.html vite.config.js -newer dist/index.html -print)" ]]; then
  npm ci --no-audit --no-fund
  npm run build
fi
echo "Open http://127.0.0.1:8765 after startup. Previously confirmed schedules resume while running."
exec .venv/bin/python server.py --enable-delivery --setup
