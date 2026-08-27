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

# Verify the documented demo credentials and the exact assessment endpoint
# before the browser UI is started. This catches stale DB/password problems.
echo "→ Running end-to-end backend smoke test…"
LOGIN_JSON="$(curl -fsS -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"$FINPILOT_DEMO_EMAIL\",\"password\":\"$FINPILOT_DEMO_PASSWORD\"}")"
ACCESS_TOKEN="$(printf '%s' "$LOGIN_JSON" | .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
# Verify the slashless route used by the Next.js same-origin proxy.  A redirect
# here would leak localhost:8000 to the browser and make the Portfolio UI hang.
PORTFOLIO_LIST_CODE="$(curl -sS -o /tmp/finpilot_portfolios.json -w '%{http_code}' \
  http://localhost:8000/api/v1/portfolios \
  -H "Authorization: Bearer $ACCESS_TOKEN")"
if [ "$PORTFOLIO_LIST_CODE" != "200" ]; then
  echo "ERROR: Slashless portfolio route returned HTTP $PORTFOLIO_LIST_CODE." >&2
  cat /tmp/finpilot_portfolios.json >&2 || true
  exit 1
fi
PORTFOLIO_ID="$(cat /tmp/finpilot_portfolios.json | \
  .venv/bin/python -c 'import json,sys; d=json.load(sys.stdin); items=d if isinstance(d,list) else d.get("items",[]); p=next((x for x in items if x.get("name")=="Assessment Demo Portfolio"), items[0] if items else None); print(p["id"] if p else "")')"
if [ -z "$PORTFOLIO_ID" ]; then
  echo "ERROR: Seeded demo portfolio was not found." >&2
  exit 1
fi
STRATEGY_CODE="$(curl -sS -o /tmp/finpilot_strategy_smoke.json -w '%{http_code}' \
  -X POST http://localhost:8000/agents/investment-strategy \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"portfolio_id\":$PORTFOLIO_ID,\"profile\":{\"risk_tolerance\":\"moderate\",\"time_horizon_years\":15,\"primary_goal\":\"retirement\",\"liquidity_needs\":\"low\",\"constraints\":[]},\"question\":\"How should I think about diversification for the next 15 years?\",\"max_research_holdings\":3,\"enable_live_search\":false}")"
if [ "$STRATEGY_CODE" != "200" ]; then
  echo "ERROR: Investment Strategy smoke test returned HTTP $STRATEGY_CODE." >&2
  cat /tmp/finpilot_strategy_smoke.json >&2 || true
  exit 1
fi
RAG_COUNT="$(cat /tmp/finpilot_strategy_smoke.json | .venv/bin/python -c 'import json,sys; d=json.load(sys.stdin); print((d.get("research_trace") or {}).get("rag_chunks_retrieved",0))')"
RESEARCH_MODE="$(cat /tmp/finpilot_strategy_smoke.json | .venv/bin/python -c 'import json,sys; d=json.load(sys.stdin); print((d.get("research_trace") or {}).get("mode",""))')"
if [ "${RAG_COUNT:-0}" -lt 1 ] || [ "$RESEARCH_MODE" != "self-contained-rag" ]; then
  echo "ERROR: Self-contained RAG smoke check failed (mode=$RESEARCH_MODE, chunks=$RAG_COUNT)." >&2
  cat /tmp/finpilot_strategy_smoke.json >&2 || true
  exit 1
fi
echo "   Backend end-to-end smoke test: PASS (RAG chunks: $RAG_COUNT)"

# --- Frontend setup ----------------------------------------------------------
cd "$ROOT/frontend"
if [ ! -f "node_modules/.finpilot-dependencies-ok" ] || [ package-lock.json -nt "node_modules/.finpilot-dependencies-ok" ]; then
  echo "→ Installing frontend dependencies…"
  npm ci
  touch node_modules/.finpilot-dependencies-ok
fi
printf 'NEXT_PUBLIC_API_URL=/backend\n' > .env.local
rm -rf .next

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

  App:                 $FRONTEND_ORIGIN
  Portfolio demo:      $FRONTEND_ORIGIN/portfolio
  Investment Strategy: $FRONTEND_ORIGIN/investment-strategy
  API docs:            $BACKEND_ORIGIN/docs
  Smoke UI:            $BACKEND_ORIGIN/demo

  Test user: $FINPILOT_DEMO_EMAIL
  Password:  $FINPILOT_DEMO_PASSWORD

  Use "Investment Strategy" in the sidebar to run the exact
  POST /agents/investment-strategy assessment flow.

  The Strategy page performs live public-web research even without a key,
  then combines current web evidence with user-scoped RAG + portfolio analytics.
  Optional: paste a Google Gemini API key to prefer Gemini Grounding.
  If the key is out of quota, the public-web path is used automatically.
======================================================================
INFO

wait
