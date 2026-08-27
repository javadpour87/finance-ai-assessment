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

- No external key is required for the reviewer smoke path: the default Strategy flow retrieves the bundled user-scoped Hybrid RAG evidence pack.
- Reviewers can optionally paste their own Google Gemini API key in the Strategy page to run live Gemini Grounding with Google Search. The key is request-scoped and is not stored. When a key is supplied, live search is fail-closed: verified search metadata and web citations are required, otherwise the UI shows an error and no fallback answer is presented. The adapter uses current Flash model failover (`gemini-3.7-flash` → `gemini-3.6-flash` → `gemini-3.5-flash`) and surfaces the model that succeeded.
- Without trusted structured quote/profile providers, deterministic valuation may still use recorded cost basis as an explicitly labeled proxy; live Google Search context is kept separate from deterministic portfolio calculations.
- The final ZIP intentionally includes `.git` because the assessment requires Git history.

## Assessment demo UI

After login, use **Investment Strategy** in the sidebar (route `/investment-strategy`) to run the exact `POST /agents/investment-strategy` flow. The page shows the research mode, RAG chunk count, live web-source count, search queries, evidence snippets, and citations. Without a key it runs self-contained RAG; with a reviewer-supplied Google Gemini API key it performs live Google Search grounding.
