# AI-powered personal finance & investment platform

Portfolio management, market research, financial-news intelligence, wealth planning, an AI copilot, and a document-RAG engine. Built with a **FastAPI** backend and a **Next.js** frontend.

> **AI Engineer assessment submission:** see [`ASSESSMENT.md`](./ASSESSMENT.md) for the architecture review, Investment Strategy Agent design/implementation, RAG review, testing notes, and Git challenge decisions.

### Assessment quick start

```bash
./start-demo.sh
```

The launcher installs pinned dependencies, runs backend tests before startup, initializes/seeds a clean local database, detects GitHub Codespaces URLs automatically, and starts both services. Its smoke test also verifies that the Investment Strategy endpoint retrieves the bundled user-scoped RAG evidence pack. It prints a reviewer smoke-test URL (`/demo`) plus the pre-seeded account `demo@finpilot.ai` / `DemoPass123!`. See [`VERIFY.md`](./VERIFY.md).

---

## Overview

FinPilot AI is a full-stack reference implementation of a modern wealth-management
product. The **backend** owns all business logic (Modules 0–12: identity, AI gateway,
document RAG, market data, analysis, portfolio, news, wealth, dashboard, notifications,
integrations). The **frontend** is presentation-only (features F1–F10) and maps backend
responses to view models. Everything runs locally with SQLite + Redis; PostgreSQL and
third-party data providers are drop-in for a production setup.

## Screens

The app ships these primary views (explore them by running locally and signing up):

- **Dashboard** — net worth, portfolio value, financial-health score, AI insight
- **Portfolio** — holdings, cost basis, realized/unrealized P&L, allocation & growth charts
- **AI Coach** — conversational financial copilot
- **Wealth** — net worth, cash flow, budgeting, AI advice
- **Market** — indices, company search & company pages
- **Settings** — profile, notifications, appearance, integrations

## Features

| Area | What it does |
|------|--------------|
| **Authentication** | JWT auth with short-lived access tokens + refresh-token rotation, Argon2 password hashing, device sessions, brute-force protection, and RBAC (Admin / Premium / Standard). |
| **Dashboard** | Consolidated wealth overview computed from the user's real data, with clean empty states for new accounts. |
| **Portfolio** | Transaction-driven holdings (buy/sell/dividend), cost-basis & P&L, allocation/performance analytics, growth chart. |
| **AI Coach** | Conversational copilot (Google Gemini) with portfolio/news/wealth context; degrades gracefully when unconfigured. |
| **Wealth** | Net-worth tracking, cash flow, budgeting, and AI wealth advice. |
| **Market** | Global indices, company search, company profile/financials/valuation pages. |
| **News** | Financial-news intelligence engine (ingestion, clustering, feeds). |
| **Settings** | Profile, security, notifications, integrations, API keys, appearance. |
| **Notifications** | In-app center with preferences and a background worker. |

## Tech Stack

- **Backend:** FastAPI (Python 3.11+), SQLAlchemy 2 (async), Alembic, Redis, Pydantic v2, PyJWT, Argon2, Google GenAI.
- **Frontend:** Next.js 16 (App Router, React 19, TypeScript), TanStack Query, Zustand, Tailwind CSS v4, ECharts, Framer Motion.
- **Data:** PostgreSQL (production) or SQLite (local). Redis required (rate limiting, brute-force guard, AI memory).

## Architecture

```
┌─────────────┐     HTTP/JSON      ┌──────────────────────────────┐
│  Next.js 16 │ ─────────────────▶ │  FastAPI (Modules 0–12)      │
│  (frontend) │ ◀───────────────── │  auth · AI · RAG · market    │
│ features/   │   axios + JWT      │  analysis · portfolio · news │
│ F1–F10      │   auto-refresh     │  wealth · dashboard · notify │
└─────────────┘                    └───────┬──────────────┬───────┘
                                           │              │
                                    ┌──────▼─────┐  ┌─────▼──────┐
                                    │ PostgreSQL │  │   Redis    │
                                    │ / SQLite   │  │  cache +   │
                                    └────────────┘  │  sessions  │
                                                    └────────────┘
```

## Prerequisites

- **Python 3.11+**
- **Node.js 20+** (Next.js 16)
- **Redis** for the normal development/production path. The assessment launcher uses the development-only in-memory adapter, so Redis is not required for `./start-demo.sh`.
- A database: SQLite works out of the box; PostgreSQL for production.

## Installation & Running Locally

**Backend**

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then edit values (SECRET_KEY must be >= 32 chars)
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DATABASE_URL="sqlite+aiosqlite:///./finpilot.db"
export REDIS_URL="redis://localhost:6379/0"

python -m app.db.seed         # seed roles
uvicorn main:app --host 0.0.0.0 --port 8000
```

API at http://localhost:8000 (docs `/docs`, health `/health`).

**Frontend**

```bash
cd frontend
npm install
cp .env.example .env.local     # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

App at http://localhost:3000.

## Environment Variables

### Backend (`backend/.env.example`)

| Variable | Required | Description |
|----------|----------|-------------|
| `SECRET_KEY` | **Yes** | JWT signing key, **≥ 32 chars**. App exits if missing/weak. |
| `DATABASE_URL` | Yes | `sqlite+aiosqlite:///./finpilot.db` or `postgresql+asyncpg://…`. |
| `REDIS_URL` | Yes | e.g. `redis://localhost:6379/0`. |
| `ENVIRONMENT` | No | `development` / `staging` / `production`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | Access-token lifetime (default 15). |
| `BACKEND_CORS_ORIGINS` | No | Comma-separated allowed origins. |
| `GEMINI_API_KEY` | No | Enables real AI Coach responses (graceful fallback if unset). |
| `FMP_API_KEY`, `FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `FRED_API_KEY`, `EXCHANGE_RATE_API_KEY` | No | Live market data; a mock adapter is used when unset. |

### Frontend (`frontend/.env.example`)

| Variable | Required | Description |
|----------|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Yes | Backend base URL (inlined at build time). |
## Assessment demo UI

After login, use **Investment Strategy** in the sidebar (route `/investment-strategy`) to run the exact `POST /agents/investment-strategy` flow from the browser. **No API key is required for research:** the default path retrieves current/recent financial headlines, public market-history metrics (including recent returns/volatility/drawdown when available), and FRED macro context, then combines them with the bundled user-scoped RAG evidence and authenticated portfolio analytics. The UI exposes the exact sources and separate market/news/macro/RAG counts in **Research pipeline** / **Evidence & transparency**. A reviewer may optionally paste a **Google Gemini API key** to prefer Gemini Grounding with Google Search. The key is request-scoped and not stored. If Gemini is invalid, rate-limited, out of quota, or unavailable, the request transparently continues through credential-free research. If LLM synthesis is also unavailable, an auditable deterministic policy engine generates cited allocation/risk/long-horizon considerations from the same evidence instead of returning a canned answer. If outbound web access itself is unavailable, only then does the agent use the explicitly labeled offline RAG pack. The Portfolio page remains intentionally lightweight and uses authenticated stored holdings only.
