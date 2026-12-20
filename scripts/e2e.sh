#!/usr/bin/env bash
# End-to-end browser tests against a throwaway database: seed -> build -> serve on a spare port -> drive Chromium.
# Needs the Playwright library with a Chromium build (`npm i -g playwright && npx playwright install chromium`
# if it is not already on the machine).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PORT="${E2E_PORT:-8765}"
TMP="$(mktemp -d)"
cleanup() { [ -n "${SERVER_PID:-}" ] && kill "$SERVER_PID" 2>/dev/null; rm -rf "$TMP"; }
trap cleanup EXIT

export APP_ENV=development
export DATABASE_URL="sqlite:///$TMP/e2e.db"
export RAG_INDEX_DIR="$TMP/index"
export DEMO_PASSWORD="e2e-$(date +%s)-pw"
export SECRET_KEY="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export WEATHER_PROVIDER=mock SCHEDULER_ENABLED=false LLM_PROVIDER=offline STT_PROVIDER=none
export TELEGRAM_BOT_TOKEN= WHATSAPP_TOKEN=

(cd frontend && npx vite build --logLevel warn)
(cd backend && .venv/bin/python -m app.migrate >/dev/null && .venv/bin/python -m app.seed >/dev/null)
(cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning) &
SERVER_PID=$!
for _ in $(seq 1 60); do curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 0.5; done

E2E_BASE_URL="http://127.0.0.1:$PORT" E2E_PASSWORD="$DEMO_PASSWORD" NODE_PATH="${NODE_PATH:-$(npm root -g)}" node frontend/e2e/e2e.cjs
