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
- The Strategy page performs credential-free research even with no API key: recent headlines (Google News RSS with Bing/Yahoo fallback), public market-history metrics (Yahoo Finance chart data with Stooq fallback), and macro context (FRED), then combines that evidence with user-scoped RAG. A reviewer can optionally paste a Google Gemini API key to prefer Gemini Grounding with Google Search. The key is request-scoped and is not stored; quota/model failures transparently fall back to the credential-free path and are surfaced in `research_trace`.
- If external LLM synthesis is unavailable, the response is produced by a transparent deterministic policy engine that consumes the same retrieved evidence, classifies broad portfolio sleeves from retrieved fund context, compares the estimated mix with an explicit profile/horizon/liquidity review band, and cites a `POLICY` evidence record. It is not a fixed prewritten strategy.
- Without trusted structured quote/profile providers, deterministic valuation may still use recorded cost basis as an explicitly labeled proxy; live public-web/Google Search context is kept separate from deterministic portfolio calculations.
- The final ZIP intentionally includes `.git` because the assessment requires Git history.

## Assessment demo UI

After login, use **Investment Strategy** in the sidebar (route `/investment-strategy`) to run the exact `POST /agents/investment-strategy` flow. The page shows the research mode, RAG count, market-data count, recent-news count, macro-source count, total web evidence, search queries, evidence snippets, and citations. Without a key it performs credential-free current research + RAG; with a reviewer-supplied Google Gemini API key it first attempts Gemini Google Search grounding. Offline self-contained RAG is only the final network-unavailable fallback.

## Architecture review PDF

A visual architecture and engineering companion is included at:

`docs/Amir-Javadpour-FinPilot-Architecture-Review.pdf`

The complete written rationale and task mapping remain in `ASSESSMENT.md`.
