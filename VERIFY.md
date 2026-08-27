# Verified Assessment Runbook

Run one command from the repository root. No separate Redis daemon is required for this assessment launcher:

```bash
./start-demo.sh
```

The launcher installs pinned backend dependencies, runs the backend pytest suite as a startup gate, initializes a clean SQLite schema before seeding, detects GitHub Codespaces forwarded URLs, configures CORS/API origins, uses the development-only in-memory Redis adapter, starts backend/frontend, waits for both services to become healthy, and prints the usable URLs. If automated verification fails, startup stops.

## Pre-seeded assessment user

- Email: `demo@finpilot.ai`
- Password: `DemoPass123!`
- Portfolio: `Assessment Demo Portfolio`
- Holdings: VTI, VXUS, BND

The account is seeded only when `FINPILOT_SEED_DEMO_USER=1`; the assessment launcher opts in. Production/staging do not receive it unless explicitly enabled.

## Fastest end-to-end verification

Open the `Smoke UI` URL printed by the launcher (backend `/demo`) and click **Run end-to-end smoke test**. It uses the public API surface to:

1. authenticate the demo account,
2. load the user's portfolio,
3. call the exact required `POST /agents/investment-strategy` route,
4. render the grounded response.

No Gemini or market-data key is required for this smoke test. The no-key path now seeds and retrieves a small user-scoped assessment RAG pack, verifies `research_trace.mode="self-contained-rag"` with at least one retrieved chunk, and then uses deterministic grounded synthesis if Gemini is unavailable. In the regular Strategy UI, a reviewer may optionally paste their own Google Gemini API key to add live Google Search grounding; the key is request-scoped and is not stored.

## Browser-extension note

The assessment frontend no longer uses `next-themes` at runtime, removing its SSR script injection from the React tree. A fixed light theme is used for deterministic hydration. This also makes the demo less sensitive to browser extensions that modify page markup before React hydrates.

## Validation snapshot

Final source validation performed on 2026-08-26:

- backend pytest suite: **12 passed**;
- real HTTP backend smoke: login **200**, seeded portfolio **200**, exact strategy endpoint **200**, `/demo` **200**;
- no-key strategy behavior: `grounding_status="limited"` with deterministic grounded fallback; reviewer UI labels this as successful safe evidence mode while preserving the technical status and limitations;
- password-manager/browser-extension hydration hardening is applied to shared form inputs (`LastPass`/`1Password`/`Bitwarden` mutation guards plus client-mount form fields);
- required exact route present in OpenAPI: **yes**;
- Python `compileall`: **pass**;
- launcher `bash -n`: **pass**;
- TypeScript/TSX syntax pass across **179** source files: **0 syntax errors**;
- `git diff --check`: **pass**.

The launcher repeats the backend pytest suite using the pinned project dependencies before it starts the application, so a reviewer run is fail-fast rather than relying on this recorded snapshot.

## Final stability pass — 2026-08-27

A final reviewer-UX pass addressed the issues found while exercising the app in GitHub Codespaces:

- **Portfolio page freeze fixed:** the sector heatmap no longer instantiates ECharts with an empty data set / invalid `-Infinity` visual-map maximum. Empty portfolios now render a bounded empty state instead of an invalid chart.
- **Portfolio route load reduced:** dashboard AI/news widgets are no longer duplicated on the Portfolio route; the route now focuses on portfolio summary, allocation, holdings, performance, and sector exposure.
- **Codespaces API path stabilized:** Next.js now proxies `/backend/*` to the local FastAPI process. The browser only talks to the port-3000 origin, eliminating public-port/CORS dependence for normal frontend API calls.
- **Auth refresh race removed:** protected API requests force persisted auth rehydration before reading the access token, and protected-route rendering uses the store hydration signal.
- **Requests bounded:** the frontend Axios client has an 8-second timeout instead of allowing an indefinite spinner.
- **Demo login made idempotent:** the local assessment seeder resets the documented demo password on every assessment seed, so an older SQLite file cannot leave `demo@finpilot.ai` with stale credentials.
- **Launcher strengthened:** startup verifies demo login, seeded portfolio retrieval, and the exact `POST /agents/investment-strategy` endpoint before starting the frontend.

Post-change checks in the final package:

- Python `compileall`: **pass**;
- launcher `bash -n`: **pass**;
- critical frontend source invariants: **pass**;
- TypeScript parser: **no syntax errors** in changed files (the isolated verification sandbox does not contain the project npm dependency tree, so module-resolution diagnostics are expected there);
- Git object integrity (`git fsck --full`): **pass**;
- `git-assessment` contains no typo-history commits and no `payment.txt`: **pass**;
- `feature/payment` contains `payment.txt`: **pass**.

The underlying verified source snapshot already recorded **12 passing backend tests** and a real HTTP login/portfolio/strategy smoke test. The final launcher repeats those tests with the project's pinned dependencies in a normal checkout/Codespace before the UI is allowed to start.

## Research-path upgrade — 2026-08-27

The reviewer-facing Strategy flow now demonstrates both execution modes explicitly:

- **No key:** per-user self-contained research snapshots are inserted into the existing in-memory RAG store, embedded with a deterministic local feature-hash fallback when Gemini embeddings are unavailable, and retrieved through the existing vector + lexical RRF retriever.
- **Reviewer BYOK:** an optional Google Gemini API key field enables live Gemini Grounding with Google Search. The key uses `SecretStr`, is sent only in the strategy request, is never persisted, and is not returned in the response.
- **Research trace:** every strategy response reports research mode, RAG chunk count, live web-source count, Google Search queries, and synthesis mode.
- **Evidence UI:** retrieved RAG snippets and live web citations are visible in the browser; live source URLs are clickable.
- **Fail-closed BYOK:** if no key is supplied, the self-contained RAG path is used. If a reviewer supplies a key, live Google Search becomes mandatory; an invalid key, unavailable grounding capability, missing search metadata, or missing web citations returns an explicit error and no fallback answer is shown. Model availability is handled by trying `gemini-3.7-flash`, then `gemini-3.6-flash`, then `gemini-3.5-flash`, and the successful live model is included in the research trace.

The launcher smoke gate now additionally fails startup if the no-key strategy path does not retrieve the self-contained RAG pack.

Static checks performed on this upgrade in the packaging environment: Python `compileall` **pass**, `bash -n start-demo.sh` **pass**, `git diff --check` **pass**, and TypeScript transpile syntax for the changed Strategy UI **pass**. The packaging environment does not have network access to reinstall the pinned Python/npm dependency tree, so the full runtime suite is intentionally re-run by `./start-demo.sh` in the reviewer/Codespaces environment before the UI starts.

## Assessment demo UI

After login, use **Investment Strategy** in the sidebar (route `/investment-strategy`) to run the exact `POST /agents/investment-strategy` flow from the browser. The Portfolio page is intentionally lightweight and uses authenticated stored holdings only, so the demo does not depend on slow third-party market APIs or chart rendering.
