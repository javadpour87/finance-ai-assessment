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

No Gemini or market-data key is required for this smoke test. The strategy agent degrades to its deterministic evidence-only fallback and labels grounding limitations instead of fabricating live evidence.

## Browser-extension note

The assessment frontend no longer uses `next-themes` at runtime, removing its SSR script injection from the React tree. A fixed light theme is used for deterministic hydration. This also makes the demo less sensitive to browser extensions that modify page markup before React hydrates.

## Validation snapshot

Final source validation performed on 2026-08-26:

- backend pytest suite: **12 passed**;
- real HTTP backend smoke: login **200**, seeded portfolio **200**, exact strategy endpoint **200**, `/demo` **200**;
- no-key strategy behavior: `grounding_status="limited"` with deterministic fallback;
- required exact route present in OpenAPI: **yes**;
- Python `compileall`: **pass**;
- launcher `bash -n`: **pass**;
- TypeScript/TSX syntax pass across **179** source files: **0 syntax errors**;
- `git diff --check`: **pass**.

The launcher repeats the backend pytest suite using the pinned project dependencies before it starts the application, so a reviewer run is fail-fast rather than relying on this recorded snapshot.
