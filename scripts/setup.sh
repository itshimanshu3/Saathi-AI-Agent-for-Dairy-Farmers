#!/usr/bin/env bash
# One-time local setup: Python venv + deps, Node deps, .env with local secrets, database schema and demo data.
# Safe to re-run. Nothing here talks to a paid service or deploys anything.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

PY="${PYTHON:-python3}"
"$PY" - <<'PYCHK' || { echo "Python 3.12+ is required (found $("$PY" --version 2>&1))."; exit 1; }
import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)
PYCHK
command -v node >/dev/null || { echo "Node.js 20+ is required for the web app."; exit 1; }
node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)' || { echo "Node.js 20+ is required (found $(node -v))."; exit 1; }

say "Backend: virtualenv and dependencies"
if [ ! -x backend/.venv/bin/python ]; then "$PY" -m venv backend/.venv; fi
backend/.venv/bin/python -m pip install --quiet --upgrade pip
backend/.venv/bin/python -m pip install --quiet -r backend/requirements.txt -r backend/requirements-dev.txt

say "Frontend: npm dependencies"
(cd frontend && npm ci --no-audit --no-fund --loglevel=error)

say "Environment file"
if [ ! -f .env ]; then
  cp .env.example .env
  secret="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  demo="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(9))')"
  # values are URL-safe base64, so they are safe inside this sed expression
  sed -i.bak -e "s|^SECRET_KEY=.*|SECRET_KEY=${secret}|" -e "s|^DEMO_PASSWORD=.*|DEMO_PASSWORD=${demo}|" .env && rm -f .env.bak
  chmod 600 .env
  echo "Created .env with a random SECRET_KEY and demo password (local only, git-ignored)."
else
  echo ".env already exists - left unchanged."
fi

say "Database schema and demo data"
(cd backend && .venv/bin/python -m app.migrate && .venv/bin/python -m app.seed)

say "Done"
demo_pw="$(grep -E '^DEMO_PASSWORD=' .env | cut -d= -f2- | sed 's/[[:space:]]*#.*$//')"
echo "Start everything with:   ./scripts/run.sh      (then open http://127.0.0.1:8000)"
echo "Demo login:              phone 9000000001 / password ${demo_pw:-demo1234}"
echo "Optional - use Groq:     put GROQ_API_KEY=... in .env (free key: https://console.groq.com/keys)"
