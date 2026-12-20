#!/usr/bin/env bash
# Every automated check. Usage: ./scripts/test.sh [--e2e] [--evals]
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
fail=0
step() {
  local name="$1"; shift
  printf '\n\033[1m==> %s\033[0m\n' "$name"
  if "$@"; then echo "PASS: $name"; else echo "FAIL: $name"; fail=1; fi
}

step "backend lint (ruff)"        bash -c 'cd backend && .venv/bin/ruff check app tests evals'
step "backend typecheck (mypy)"   bash -c 'cd backend && .venv/bin/mypy app'
step "backend tests (pytest)"     bash -c 'cd backend && .venv/bin/python -m pytest -q'
step "migrations match models"    bash -c 'cd backend && t=$(mktemp -d) && DATABASE_URL=sqlite:///$t/m.db .venv/bin/alembic upgrade head >/dev/null && DATABASE_URL=sqlite:///$t/m.db .venv/bin/alembic check; r=$?; rm -rf "$t"; exit $r'
step "frontend typecheck (tsc)"   bash -c 'cd frontend && npx tsc -b'
step "frontend lint (oxlint)"     bash -c 'cd frontend && npx oxlint --deny-warnings'
step "frontend tests (vitest)"    bash -c 'cd frontend && npx vitest run'
step "frontend build (vite)"      bash -c 'cd frontend && npx vite build --logLevel warn'
step "dependency audit (npm)"     bash -c 'cd frontend && npm audit --omit=dev --audit-level=high'
for arg in "$@"; do
  case "$arg" in
    --e2e) step "end-to-end (Playwright)" ./scripts/e2e.sh ;;
    --evals) step "agent evaluation" bash -c 'cd backend && .venv/bin/python -m evals.run_evals' ;;
  esac
done
echo
[ $fail -eq 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"
exit $fail
