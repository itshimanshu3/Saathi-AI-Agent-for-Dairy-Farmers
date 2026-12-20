#!/usr/bin/env bash
# Development mode: FastAPI with auto-reload on :8000 and the Vite dev server (hot reload) on :5173.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
[ -x backend/.venv/bin/python ] || ./scripts/setup.sh
(cd backend && .venv/bin/python -m app.migrate && .venv/bin/python -m app.seed)
trap 'kill 0' EXIT INT TERM
(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload) &
(cd frontend && npm run dev -- --host 127.0.0.1) &
echo "==> API on http://127.0.0.1:8000  ·  web app on http://127.0.0.1:5173"
wait
