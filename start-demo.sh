#!/usr/bin/env bash
#
# FinPilot assessment launcher — one-command local/Codespaces demo.
# Usage:  ./start-demo.sh
# Stop:   Ctrl+C
#
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

# --- Runtime discovery -------------------------------------------------------
if command -v python3.11 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3.11)"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "ERROR: Python 3.11+ is required." >&2
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: Python 3.11+ is required.")
PY

if ! command -v npm >/dev/null 2>&1; then
  echo "ERROR: Node/npm is required (Node 20+ recommended)." >&2
  exit 1
fi

# The assessment launcher uses the development-only in-memory Redis adapter.
# Production/staging still require the real Redis client/service.
export FINPILOT_IN_MEMORY_REDIS="${FINPILOT_IN_MEMORY_REDIS:-1}"

# Codespaces needs browser-visible forwarded origins rather than localhost URLs.
if [[ -n "${CODESPACE_NAME:-}" && -n "${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-}" ]]; then
  FRONTEND_ORIGIN="https://${CODESPACE_NAME}-3000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
  BACKEND_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
else
  FRONTEND_ORIGIN="http://localhost:3000"
  BACKEND_ORIGIN="http://localhost:8000"
fi

# --- Backend setup -----------------------------------------------------------
cd "$ROOT/backend"
if [ ! -d ".venv" ]; then
  echo "→ Creating backend virtualenv…"
  "$PYTHON_BIN" -m venv .venv
fi

if [ ! -f ".venv/.finpilot-requirements-ok" ] || [ requirements.txt -nt ".venv/.finpilot-requirements-ok" ]; then
  echo "→ Installing backend dependencies…"
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r requirements.txt
  touch .venv/.finpilot-requirements-ok
fi

export SECRET_KEY="${SECRET_KEY:-$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')}"
export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///./finpilot.db}"
export REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
export ENVIRONMENT="${ENVIRONMENT:-development}"
export BACKEND_CORS_ORIGINS="${BACKEND_CORS_ORIGINS:-$FRONTEND_ORIGIN}"
export FINPILOT_SEED_DEMO_USER="${FINPILOT_SEED_DEMO_USER:-1}"
export FINPILOT_DEMO_EMAIL="${FINPILOT_DEMO_EMAIL:-demo@finpilot.ai}"
export FINPILOT_DEMO_PASSWORD="${FINPILOT_DEMO_PASSWORD:-DemoPass123!}"

# Gate startup on the repository's automated backend verification. Tests run
# against their own SQLite database and the in-memory Redis adapter.
if [ "${FINPILOT_SKIP_TESTS:-0}" != "1" ]; then
  echo "→ Running backend assessment tests…"
  ENVIRONMENT=test \
  DATABASE_URL="sqlite+aiosqlite:///./test_finpilot.db" \
  FINPILOT_IN_MEMORY_REDIS=1 \
  SECRET_KEY="$SECRET_KEY" \
    .venv/bin/python -m pytest -q
  rm -f test_finpilot.db
fi

# Seed runs before Uvicorn, so create the schema first on a clean checkout.
echo "→ Initializing database schema…"
.venv/bin/python - <<'PYDB'
import asyncio
import app.models
from app.core.database import Base, engine

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

asyncio.run(init_db())
PYDB

echo "→ Seeding roles and assessment demo data…"
.venv/bin/python -m app.db.seed

echo "→ Starting backend on http://localhost:8000 …"
.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

cleanup() {
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Fail fast if backend did not actually start.
for _ in {1..60}; do
  if curl -fsS http://localhost:8000/openapi.json >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "ERROR: Backend exited during startup." >&2
    exit 1
  fi
  sleep 0.5
done
if ! curl -fsS http://localhost:8000/openapi.json >/dev/null 2>&1; then
  echo "ERROR: Backend did not become ready in time." >&2
  exit 1
fi

# --- Frontend setup ----------------------------------------------------------
cd "$ROOT/frontend"
if [ ! -f "node_modules/.finpilot-dependencies-ok" ] || [ package-lock.json -nt "node_modules/.finpilot-dependencies-ok" ]; then
  echo "→ Installing frontend dependencies…"
  npm ci
  touch node_modules/.finpilot-dependencies-ok
fi
printf 'NEXT_PUBLIC_API_URL=%s\n' "$BACKEND_ORIGIN" > .env.local

echo "→ Starting frontend on http://localhost:3000 …"
npm run dev &
FRONTEND_PID=$!

for _ in {1..120}; do
  if curl -fsS http://localhost:3000 >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
    echo "ERROR: Frontend exited during startup." >&2
    exit 1
  fi
  sleep 0.5
done
if ! curl -fsS http://localhost:3000 >/dev/null 2>&1; then
  echo "ERROR: Frontend did not become ready in time." >&2
  exit 1
fi

cat <<INFO

======================================================================
  FinPilot assessment demo is READY.

  App:       $FRONTEND_ORIGIN
  API docs:  $BACKEND_ORIGIN/docs
  Smoke UI:  $BACKEND_ORIGIN/demo

  Test user: $FINPILOT_DEMO_EMAIL
  Password:  $FINPILOT_DEMO_PASSWORD

  The Smoke UI exercises the real login + portfolio +
  POST /agents/investment-strategy flow without requiring Gemini keys.
======================================================================
INFO

wait
