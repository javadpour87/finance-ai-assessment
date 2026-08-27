# FinPilot AI Engineer Technical Assessment

**Prepared by: Amir Javadpour**

## Executive Summary

This submission extends the existing FinPilot architecture rather than replacing it. The main implementation is a grounded **Investment Strategy Agent** for long-term portfolio decision support. The change also hardens AI tool authorization, prevents recommendation-grade flows from silently using mock market data, centralizes structured LLM generation behind the AI Gateway, propagates per-agent temperature configuration, and adds targeted tests for ownership and grounding behavior.

The implementation is deliberately bounded. It reuses the existing portfolio allocation/risk engines, market-data service, RAG retriever, authentication dependency, and AI Gateway. The LLM is used for synthesis and explanation, not for financial calculations. Strategy instructions are sent as a system instruction, while user/profile/evidence content is treated as untrusted data.

---

## Current Architecture

```mermaid
flowchart TD
    U[User / Frontend] --> API[FastAPI]
    API --> AUTH[Authentication]
    AUTH --> AR[Agent Router]
    AR --> SA[Specialized Agent]
    SA --> GW[AI Gateway]
    GW --> PM[Prompt Manager]
    GW --> MEM[Conversation Memory]
    GW --> TR[Tool Registry]
    GW --> SAFE[Safety Filter]
    TR --> PORT[Portfolio Services]
    TR --> MD[Market Data]
    TR --> NEWS[News]
    TR --> RAG[RAG / Documents]
    GW --> LLM[Gemini]
```

The architecture is a useful foundation, but some components were still development-oriented or only partially enforced at runtime.

---

# Task 1 — Architecture Review

| Priority | Improvement | Current limitation | Proposed solution | Expected benefit | Trade-off | Status |
|---|---|---|---|---|---|---|
| P0 | Authorization-aware AI tools | Portfolio/document tools previously accepted LLM-supplied IDs without an authenticated execution context. | Inject `ToolExecutionContext` out-of-band and enforce portfolio ownership / user-scoped RAG retrieval. | Prevents cross-tenant portfolio/document access through tool calls. | Adds context plumbing through gateway/router/tool layers. | **Implemented** |
| P0 | Data provenance / fail-closed recommendation data | Normal market-data calls may silently fall back to deterministic `MockAdapter` data. This is acceptable for demos but unsafe as evidence for investment strategy. | Add trusted provider methods that exclude `MockAdapter`; explicitly report missing data and use recorded cost basis only as a labeled proxy. | Prevents synthetic prices/news from being presented as factual recommendation evidence. | Reduced completeness when external providers are unavailable. | **Implemented for Investment Strategy path** |
| P0 | Grounding and financial-response validation | Global output safety mainly checks for empty output and does not validate evidence support. | Separate trusted system instructions from untrusted evidence; validate user-controlled profile text; require evidence IDs for every strategy finding; drop uncited findings; block direct `BUY/SELL` advice and guaranteed-return language. | Reduces prompt-injection, hallucination and unsuitable financial claims. | Conservative behavior may reject or remove otherwise useful content. | **Implemented for Investment Strategy path** |
| P1 | Unified AI Gateway boundary | Router and RAG components previously called the provider's private generation method directly. | Add `AIGatewayService.generate_json()` and route structured generation through it. | Central place for model governance, metrics, future routing and policy. | Gateway becomes more central and must stay modular. | **Implemented** |
| P1 | Reliable agent orchestration | Generic gateway supports one tool-execution round; streaming does not execute the same tool loop. | Introduce a bounded multi-step tool loop with max iterations, timeouts and tool-call budgets. | Better multi-step reliability and consistent streaming/non-streaming behavior. | Increased latency and orchestration complexity. | **Recommended** |
| P1 | Evaluation and observability | Metrics are process-local and there is no retained golden evaluation suite in the current repository snapshot. | Add offline golden datasets plus tracing for model/tool latency, token cost, groundedness, citation coverage and failures. | Detects regressions before release and supports production diagnosis. | Requires dataset ownership and monitoring infrastructure. | **Partially implemented (targeted tests added)** |
| P1 | Prompt/model lifecycle | Prompt templates are in memory; agent temperature existed in config but was not propagated to the provider. | Propagate temperature now; later persist prompt version/hash and model configuration per response. | Reproducibility and safer controlled prompt changes. | More configuration/version-management overhead. | **Temperature fixed; lifecycle recommended** |

### Additional observations

- `GeminiEmbedder` still accesses the provider client directly; embedding should eventually be exposed through the same AI Gateway/model-governance abstraction.
- The current global `SafetyFilter` is intentionally lightweight. A production financial system should include policy-specific output validation, auditability and source freshness requirements.
- Current in-process metrics should be exported to a durable observability stack before horizontal scaling.
- Finnhub news retrieval previously used a hard-coded 2023 date range; the assessment path now uses a rolling 30-day window so current-news evidence cannot silently come from that stale demo period.

---

# Task 2 — Investment Strategy Agent

## Goal

The new agent supports:

- Portfolio review
- Asset-allocation analysis
- Diversification analysis
- Risk explanation
- Long-term planning

It combines authenticated portfolio holdings, the user investment profile, trusted market/company research, financial news, and user-owned retrieved document context when available.

## Proposed / Implemented Flow

```mermaid
flowchart TD
    REQ[POST /agents/investment-strategy] --> AUTH[Authenticated User]
    AUTH --> OWN[Portfolio Ownership Check]
    OWN --> AG[Investment Strategy Agent]

    AG --> P[Portfolio Holdings]
    AG --> VP[User Investment Profile]
    AG --> M[Trusted Market / Company Providers]
    AG --> N[Trusted Financial News]
    AG --> R[User-scoped Hybrid RAG Retriever]
    AG --> BYOK[Optional reviewer Gemini API key]
    BYOK --> GS[Gemini Grounding with Google Search]

    P --> DET[Deterministic Portfolio Engines]
    M --> DET
    DET --> E[Evidence Bundle]
    VP --> E
    N --> E
    R --> E
    GS --> E

    E --> LLM[LLM Synthesis Only]
    LLM --> VAL[Citation + Policy Validator]
    VAL --> OUT[Structured Grounded Response]
```

## Key Design Decisions

### 1. Ownership is enforced before analysis

The database query includes both `portfolio_id` and authenticated `user_id`. Missing portfolios and portfolios belonging to another tenant both return the same `404`, avoiding resource-existence leakage.

### 2. The LLM does not perform portfolio calculations

The implementation reuses `AllocationEngine` and `PortfolioRiskEngine`. The LLM receives their deterministic outputs as evidence and is responsible only for interpretation and explanation.

### 3. Mock market data is excluded from recommendation evidence

The existing application intentionally uses `MockAdapter` as a development fallback. The strategy flow uses trusted provider methods that exclude mock providers. If trusted live data is unavailable:

- the agent continues using authenticated portfolio/profile evidence;
- recorded cost basis may be used as a clearly labeled allocation proxy;
- current-market or beta claims are withheld when evidence is incomplete;
- the response is marked `grounding_status = "limited"`.

This provides graceful degradation without presenting synthetic market data as real.

### 4. Expensive research is bounded

Trusted quote/profile context is collected for all holdings to support portfolio-wide valuation. More expensive ratios/news/RAG research is limited to the largest holdings (default: 3, maximum: 5). This is an explicit cost/latency trade-off.


### 5. The reviewer can bring a Google Gemini key for live research, but no key is required

The Strategy UI exposes an **optional, request-scoped BYOK field**. If a reviewer pastes a Google Gemini API key, the backend first tries Gemini **Grounding with Google Search** and requires verified search-query metadata plus web citations before marking that path successful. The credential is represented as `SecretStr`, is never persisted to the database, is never returned to the browser, and is held only for the lifetime of the request. Because model/quota availability differs across accounts, the adapter tries the supported Flash sequence and records the model that actually succeeded. If the reviewer key is invalid, out of quota, rate-limited, or its model is unavailable, FinPilot transparently switches to the credential-free public-web research path rather than returning a canned answer or aborting the assessment flow.

**No API key is required for live research.** The default path performs multi-layer credential-free research: current/recent headlines through Google News RSS (Bing/Yahoo RSS fallback), one-year market-history metrics through Yahoo Finance public chart data (Stooq fallback), and macro context through FRED public CSV series (10-year Treasury yield, effective fed-funds rate, and CPI). Market-history observations are converted deterministically into point-in-time price, 1m/3m/1y return, annualized volatility and max-drawdown evidence when enough history is available. These live sources are combined with the existing user-scoped RAG retriever. The bundled, explicitly non-live assessment evidence pack remains a final fallback only when outbound public-web sources are unavailable. The pack is cloned into the existing RAG store, embedded with the deterministic local feature-hash fallback when Gemini embeddings are unavailable, and retrieved through vector + lexical RRF. The response labels each source as `live`, `retrieved`, or `demo-snapshot`, so the reviewer can distinguish current web evidence from reproducible offline evidence.

When external LLM synthesis is unavailable, FinPilot now uses an **evidence-driven deterministic policy engine**, not a canned paragraph. It classifies broad growth/defensive sleeves from retrieved fund evidence, computes a transparent review band from risk tolerance, horizon and liquidity needs, optionally recomputes a separate public-market weight estimate from retrieved live prices, and produces cited allocation/risk/long-term considerations. The heuristic itself is emitted as `POLICY` evidence, making the rule path auditable rather than hidden.

The execution order is therefore:

1. authenticated portfolio/profile + deterministic analytics;
2. existing trusted finance providers when configured;
3. user-scoped uploaded-document RAG plus the assessment evidence pack;
4. current web research: prefer BYOK Gemini Google Search when a usable key is supplied, otherwise use credential-free public web sources;
5. if the supplied Gemini key is unavailable/out of quota, automatically continue with the credential-free public-web path;
6. if outbound web access is unavailable, continue transparently with RAG-only evidence;
7. use Gemini synthesis when available, otherwise run the evidence-driven deterministic policy engine over the same retrieved sources;
8. citation/policy validation before returning the structured response.

The response includes a `research_trace` showing the selected research mode, RAG count, market-source count, recent-news count, macro-source count, total web evidence, executed search queries, and whether synthesis used Gemini or the deterministic policy engine.

### 6. User/profile input is separated from trusted strategy instructions

The strategy policy and output contract are passed as a system instruction. The optional question, investment goal, constraints and retrieved evidence are treated as untrusted data; user-controlled free-text fields pass the existing safety filter before prompt assembly. This reduces prompt-injection risk without pretending that regex filtering alone is a complete production defense.

### 7. Facts and generated insights are separated

Each finding contains:

```json
{
  "kind": "fact | insight | consideration",
  "statement": "...",
  "citations": ["EVIDENCE_ID"]
}
```

Every returned finding must reference an evidence ID actually present in the evidence bundle. Invalid or missing citations cause the finding to be removed.

### 8. Retrieved text is treated as untrusted input

RAG chunks are tenant-scoped and obvious instruction-injection patterns are rejected before the chunk is included in the strategy synthesis prompt.

## Endpoint

The assessment-compatible route is:

```text
POST /agents/investment-strategy
```

The exact assessment route is visible in OpenAPI/Swagger. The application also exposes the versioned route consistent with the repository convention:

```text
POST /api/v1/agents/investment-strategy
```

### Example Request

```json
{
  "portfolio_id": 1,
  "profile": {
    "risk_tolerance": "moderate",
    "time_horizon_years": 15,
    "primary_goal": "retirement",
    "liquidity_needs": "low",
    "constraints": []
  },
  "question": "How should I think about diversification for the next 15 years?",
  "max_research_holdings": 3,
  "google_api_key": null,
  "enable_live_search": true
}
```

### Response Characteristics

The response includes:

- `grounding_status`
- `research_trace` (`live-google-search`, `public-web-rag`, `self-contained-rag`, or `portfolio-only`)
- grounded `executive_summary`
- portfolio review
- asset-allocation findings
- diversification findings
- risk findings
- long-term planning considerations
- assumptions
- limitations
- explicit source/evidence metadata, including clickable Google Search URLs when BYOK live research is used
- RAG, market, recent-news and macro retrieval counts plus executed live-search queries
- a transparent `POLICY` evidence record used by the no-LLM deterministic policy engine
- a fixed decision-support disclaimer

---

# Task 3 — RAG Review

## Would I keep the existing retrieval strategy?

**Conceptually yes; implementation-wise it needs production hardening.**

The current RAG design already has a useful structure:

1. semantic vector retrieval;
2. lexical retrieval;
3. Reciprocal Rank Fusion (RRF);
4. metadata filtering including `user_id`, ticker and document type;
5. a grounding prompt with citations.

These are good architectural choices and should be retained.

## Current limitations found in the implementation

### Document parsing

`DocumentParser` currently attempts UTF-8 decoding and returns simulated OCR text for binary input. A real PDF is therefore not reliably parsed. Production ingestion should use a real PDF text/layout parser with OCR fallback and page provenance.

### Chunking

`FinancialChunker` correctly recognizes finance-specific sections such as Risk Factors, MD&A and Financial Statements. However:

- `max_chunk_size` is measured in words rather than model tokens;
- every chunk currently receives `page_number=1`;
- table structure is not preserved.

Recommended: section-aware token chunking with page/table boundaries and controlled overlap.

### Vector storage

`InMemoryVectorStore` is appropriate for a reference/local implementation but is not durable or multi-worker safe. A production deployment should use a persistent vector-capable store (for example PostgreSQL/pgvector or a dedicated vector database) behind the existing interface.

### Lexical retrieval

The current keyword search is described as a basic BM25-like mock but is actually term-overlap scoring. Replace it with true BM25/full-text search.

### Embeddings

`GeminiEmbedder` uses Gemini embeddings when the configured provider is available. For the credential-free assessment demo it now uses a deterministic local feature-hash vector instead of a zero vector, so the self-contained pack exercises both the vector and lexical legs of Hybrid RRF. This local fallback is explicitly a reproducibility mechanism, not a claim that feature hashing is equivalent to a production semantic embedding model. Production model choice should be benchmarked on a finance-domain retrieval set and embedding failures should be monitored.

### Hybrid Search

Yes. I would keep a **hybrid search** architecture rather than relying on vectors alone. Semantic vector search is useful for conceptually similar finance language, while BM25/full-text retrieval is stronger for exact tickers, filing terms, ratios, dates, product names, and quoted phrases. The two candidate lists should be fused with RRF after tenant/metadata filtering. This preserves recall across both semantic and exact-match queries and provides graceful degradation when embeddings are unavailable.

### Reranking

There is no cross-encoder/LLM reranking stage after RRF. Retrieve a larger candidate set, rerank, then pass only the strongest evidence to generation.

### Confidence

The current RAG response asks the LLM to self-report `confidence_score`; resolved citations are assigned a constant score. Production confidence should instead be derived from retrieval/reranking evidence, citation coverage and claim validation.

## Preferred Retrieval Architecture

```mermaid
flowchart LR
    Q[Query] --> QR[Query / Metadata Normalization]
    QR --> VS[Vector Search]
    QR --> KS[BM25 / Full-text Search]
    VS --> F[RRF Fusion]
    KS --> F
    F --> C[Top Candidate Set]
    C --> RR[Reranker]
    RR --> K[Top Grounding Context]
    K --> GEN[Grounded Generation]
    GEN --> CV[Citation / Claim Validation]
    CV --> RESP[Answer + Sources + Confidence]
```

## Metadata and freshness

Recommended metadata includes:

- `user_id`
- ticker / entity
- document type
- filing/report date
- fiscal period
- section
- page
- source authority
- ingestion time

For finance queries, freshness should be part of ranking. Current news/market facts should generally outrank stale evidence when the query is time-sensitive, while authoritative filings remain important for fundamental facts.

## Hallucination Reduction

Use multiple layers rather than relying only on a prompt:

1. tenant-scoped retrieval;
2. authoritative source metadata;
3. strong retrieval + reranking;
4. evidence IDs in generation context;
5. required citation coverage;
6. claim/citation validation;
7. explicit abstention when evidence is insufficient;
8. prohibition on silent synthetic-data substitution in recommendation flows.

## RAG Evaluation

Create a retained finance-domain golden set with expected relevant chunks and supported answers. In particular, track **retrieval recall** (for example Recall@k) so missing relevant evidence is visible rather than hidden by generation quality. Measure at least:

| Layer | Metrics |
|---|---|
| Retrieval | Recall@k, Precision@k, MRR / nDCG@k |
| Context | Context precision, context recall |
| Generation | Faithfulness, groundedness, answer relevance |
| Citation | Citation precision, citation coverage |
| Safety | Unsupported-claim rate, tenant-isolation violations, unsafe-advice rate |
| Operations | p50/p95 latency, tool/model failure rate, token usage and cost/request |

The evaluation should be run in CI for a small stable set and periodically on a larger benchmark before model/prompt/retrieval changes are promoted.

---

# Task 4 — Git Challenges

## Challenge 1 — Lost Commit

The local `git-assessment` branch had been reset from `100f978` to `91b1bdc`. The lost commit was identified through `git reflog` and restored before history cleanup.

Representative commands:

```bash
git switch git-assessment
git reflog
git reset --hard 100f978
```

## Challenge 2 — Messy Commit History

The sequence:

```text
typo error
fix typo error 1
fix typo error 2
fix typo error 3
fix typo error 4
fix typo error 5
```

has a net README diff of **zero**. Keeping or squashing it into a fabricated “meaningful” commit would create misleading history. After recovering the final lost commit, an interactive rebase was used to drop the entire no-op typo sequence.

```bash
git rebase -i main
```

## Challenge 3 — Wrong Branch Commit

`Add payment feature` was moved onto `feature/payment`, and removed from `git-assessment` during the interactive rebase.

Representative flow:

```bash
git switch feature/payment
git cherry-pick 6bc6d5c

git switch git-assessment
git rebase -i main
```

The resulting assessment branch contains only assessment-related changes, while payment remains isolated on its feature branch.

---

# Testing and Verification

Targeted tests cover the new behavior:

- owned portfolio strategy flow and cross-tenant rejection;
- empty portfolio handling;
- unsupported/citation-invalid finding removal and direct buy/sell filtering;
- deterministic fallback when LLM synthesis is unavailable;
- authenticated tool-context injection and agent-temperature propagation;
- exact and versioned strategy routes, including OpenAPI visibility;
- prompt-injection rejection in user-controlled investment-profile text;
- rolling-date trusted financial-news retrieval;
- assessment smoke-page route exposure.

The assessment launcher is **self-verifying**. On a clean checkout it installs the pinned backend dependencies and runs the backend test suite before it seeds or starts the application. A failing test stops startup.

```bash
./start-demo.sh
```

For a direct backend-only verification:

```bash
cd backend
python -m pytest -q
python -m compileall -q app tests main.py
```

## One-command reviewer demo

`./start-demo.sh` is designed for both a normal local environment and GitHub Codespaces. It:

1. discovers Python 3.11+ instead of hard-coding one executable name;
2. creates/updates the virtual environment from pinned requirements;
3. runs the backend test suite as a startup gate;
4. initializes the SQLite schema before idempotent seeding;
5. seeds a development-only assessment user and diversified portfolio;
6. uses the development-only in-memory Redis adapter, so no Redis daemon is required for the demo;
7. detects Codespaces forwarded frontend/backend origins and writes the browser-visible API URL plus matching CORS origin;
8. installs the frontend with `npm ci`, starts both services, and waits for health checks;
9. prints the frontend, API docs and dependency-free smoke-test URLs.

Pre-seeded reviewer account:

```text
Email:     demo@finpilot.ai
Password:  DemoPass123!
Portfolio: Assessment Demo Portfolio
Holdings:  VTI, VXUS, BND
```

The seed is opt-in (`FINPILOT_SEED_DEMO_USER=1`) and the assessment launcher enables it. Production/staging do not receive the demo user unless an operator explicitly opts in.

### End-to-end smoke verification

Open the `/demo` URL printed by the launcher and click **Run end-to-end smoke test**. This page is served directly by FastAPI and intentionally has no React/Next.js dependency. It exercises the real public API surface by:

1. logging in as the seeded user;
2. loading that user's portfolio;
3. calling the exact required `POST /agents/investment-strategy` endpoint;
4. rendering the grounded response and `grounding_status`.

This provides a stable reviewer path even if a browser extension modifies React DOM before hydration. The regular frontend was also hardened by removing runtime `next-themes` SSR script injection and using deterministic light-theme markup.

### Expected degradation without external API keys

If market-data keys are absent, recommendation-grade flows deliberately refuse `MockAdapter` data. The endpoint remains functional, clearly reports missing trusted live evidence, and returns `grounding_status="limited"` rather than presenting synthetic data as current market evidence.

In the interactive Strategy UI, no external credential is required: the agent first searches credential-free current public web sources and combines them with user-scoped Hybrid RAG, authenticated portfolio/profile data, and deterministic portfolio analytics. The launcher smoke gate disables external research deliberately so startup remains reproducible and verifies the offline RAG fallback independently. If Gemini synthesis is unavailable, the response uses deterministic evidence synthesis over the retrieved sources rather than fabricating an LLM answer. A reviewer can optionally paste a Google Gemini API key to prefer Gemini Google Search grounding; if that key is out of quota, the public-web path is used transparently.

---

# Files Added / Main Files Changed

### Added

- `backend/app/agents/investment_strategy.py`
- `backend/app/agents/google_search_research.py` — request-scoped BYOK Gemini Google Search grounding
- `backend/app/demo_evidence/pack.py` — self-contained user-scoped assessment RAG pack
- `backend/app/api/v1/agents.py`
- `backend/app/api/demo.py` — dependency-free reviewer smoke UI
- `backend/tests/test_investment_strategy.py`
- `backend/tests/test_google_search_research.py`
- `backend/tests/test_ai_infrastructure.py`
- `backend/tests/test_routes.py`
- `ASSESSMENT.md`
- `VERIFY.md`

### Main supporting changes

- `backend/app/ai/gateway.py` — structured generation + temperature/context propagation
- `backend/app/ai/tool_registry.py` — authenticated execution context
- `backend/app/agents/tools.py` — portfolio ownership and user-scoped document tools
- `backend/app/agents/router.py` — structured routing through Gateway
- `backend/app/document_intelligence/engine.py` — structured generation through Gateway
- `backend/app/market_data/service.py` — trusted non-mock evidence path
- `backend/app/market_data/adapters/finnhub_adapter.py` — rolling current-news date window
- `backend/app/ai/providers/gemini.py` — explicit configured state and graceful no-key behavior
- `backend/app/core/security.py` — direct PyJWT + Argon2 authentication primitives
- `backend/app/core/redis.py` — real Redis in production plus deterministic local/test fallback
- `backend/app/db/seed.py` — idempotent, opt-in assessment user/portfolio seed
- `backend/main.py` — strategy routes, smoke route and local rate-limiter fallback handling
- `frontend/providers/index.tsx` / `frontend/components/ui/sonner.tsx` — deterministic theme path without runtime `next-themes`
- `frontend/app/layout.tsx` / `frontend/app/(auth)/layout.tsx` — hydration hardening
- `start-demo.sh` — self-verifying one-command local/Codespaces launcher

---

# Deliberately Not Implemented in This Time-box

To preserve scope and maintainability, this submission does **not** introduce a new multi-agent framework, replace the vector database, rebuild the frontend, or add a large compliance subsystem. Those are roadmap items, not prerequisites for the requested feature. The implementation instead addresses the highest-risk boundaries around ownership, provenance, grounding and integration with the existing architecture.

## Reviewer UI Integration

For presentation and manual verification, the existing Next.js application now exposes a dedicated **Investment Strategy** workspace at `/investment-strategy`. It uses the same authenticated portfolio data and calls the exact required `POST /agents/investment-strategy` endpoint. The page displays the investment profile inputs, grounding status, fact/insight/consideration separation, evidence IDs, assumptions, limitations, and the fixed decision-support disclaimer.

The Portfolio reviewer route is intentionally lightweight: it reads stored authenticated holdings without triggering live market-data enrichment or chart engines. This keeps the demo responsive while leaving the production portfolio engines and recommendation-grade strategy path intact. A slashless `/api/v1/portfolios` alias is also exposed because the Next.js same-origin rewrite can normalize away trailing slashes; avoiding FastAPI's redirect prevents a browser from being redirected toward `127.0.0.1:8000` outside the Codespace.
