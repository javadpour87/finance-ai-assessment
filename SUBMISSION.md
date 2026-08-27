# Submission — Amir Javadpour

## Run

```bash
chmod +x start-demo.sh
./start-demo.sh
```

The launcher performs the backend assessment tests, initializes SQLite, seeds a deterministic reviewer account and portfolio, verifies login, and calls the exact required `POST /agents/investment-strategy` endpoint before starting the Next.js UI.

## Reviewer login

- Email: `demo@finpilot.ai`
- Password: `DemoPass123!`

## Reviewer URLs

The launcher prints the correct local or GitHub Codespaces URLs. The backend `/demo` page is a dependency-free end-to-end smoke UI for the core assessment flow.

## Notes

- No external key is required. The launcher smoke path intentionally verifies the reproducible RAG-only fallback, while the interactive Strategy page enables live credential-free public-web research by default.
- The Strategy page performs credential-free live public-web research even with no API key (Google News RSS with Bing/Yahoo fallback plus Stooq market snapshots), then combines that evidence with user-scoped RAG. A reviewer can optionally paste a Google Gemini API key to prefer Gemini Grounding with Google Search. The key is request-scoped and is not stored; quota/model failures transparently fall back to the public-web path and are surfaced in `research_trace`.
- Without trusted structured quote/profile providers, deterministic valuation may still use recorded cost basis as an explicitly labeled proxy; live public-web/Google Search context is kept separate from deterministic portfolio calculations.
- The final ZIP intentionally includes `.git` because the assessment requires Git history.

## Assessment demo UI

After login, use **Investment Strategy** in the sidebar (route `/investment-strategy`) to run the exact `POST /agents/investment-strategy` flow. The page shows the research mode, RAG chunk count, live web-source count, search queries, evidence snippets, and citations. Without a key it performs live credential-free public-web research + RAG; with a reviewer-supplied Google Gemini API key it first attempts Gemini Google Search grounding. Offline self-contained RAG is only the final network-unavailable fallback.
