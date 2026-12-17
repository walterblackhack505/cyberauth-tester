#!/usr/bin/env bash
# CyberAuth Tester - Linux / macOS / GitHub Codespaces startup script
#   ./start.sh        development: API on :8000 + Vite dev server on :5173
#   ./start.sh prod   build the frontend and serve everything from :8000
set -euo pipefail
cd "$(dirname "$0")"

command -v python3 >/dev/null || { echo "Python 3.10+ is required"; exit 1; }
command -v npm >/dev/null || { echo "Node.js 20+ is required"; exit 1; }
[ -f .env ] || { [ -f .env.example ] && cp .env.example .env; }

echo "[1/3] Python environment"
[ -x backend/.venv/bin/python ] || python3 -m venv backend/.venv
backend/.venv/bin/pip install -q --upgrade pip
backend/.venv/bin/pip install -q -r backend/requirements.txt

echo "[2/3] Frontend dependencies"
[ -d frontend/node_modules ] || npm --prefix frontend install --no-audit --no-fund

if [ "${1:-}" = "prod" ]; then
  echo "[3/3] Building frontend; serving on http://127.0.0.1:8000"
  npm --prefix frontend run build
  cd backend && exec .venv/bin/python -m app.main
fi

echo "[3/3] Starting API (http://127.0.0.1:8000) and UI (http://127.0.0.1:5173)"
(cd backend && exec .venv/bin/python -m app.main) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT INT TERM
for _ in $(seq 1 30); do
  curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1 && break
  sleep 0.5
done
npm --prefix frontend run dev
