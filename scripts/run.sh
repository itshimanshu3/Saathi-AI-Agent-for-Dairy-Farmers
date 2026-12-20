#!/usr/bin/env bash
# Single command to run the app locally: (setup if needed) -> build the web app -> migrate -> seed -> serve.
# Serves API + web app on http://127.0.0.1:8000 (bound to localhost only).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

if [ ! -x backend/.venv/bin/python ] || [ ! -d frontend/node_modules ] || [ ! -f .env ]; then
  ./scripts/setup.sh
fi

# rebuild the web app when any source file is newer than the last build
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src frontend/index.html -newer frontend/dist/index.html -print -quit)" ]; then
  echo "==> Building web app"
  (cd frontend && npm run build --silent)
fi

cd backend
.venv/bin/python -m app.migrate
.venv/bin/python -m app.seed
echo "==> Saathi is starting on http://${HOST}:${PORT}  (API docs: /api/docs, Ctrl+C to stop)"
exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT"
