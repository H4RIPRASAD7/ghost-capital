#!/usr/bin/env bash
# Paper Trading Terminal - macOS/Linux launcher. Needs Python 3.11+ and Node.js 20+.
set -e
cd "$(dirname "$0")"
[ -d backend/.venv ] || python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -q -r backend/requirements.txt
backend/.venv/bin/python scripts/setup_env.py
(cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACK=$!
trap "kill $BACK" EXIT
cd frontend
[ -d node_modules ] || npm install
echo "Open http://localhost:3000 in your browser."
npm run dev
