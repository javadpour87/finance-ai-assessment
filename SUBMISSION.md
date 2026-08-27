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

- No external Gemini or market-data key is required for the reviewer smoke path.
- Without trusted external market-data providers, the strategy intentionally returns `grounding_status=limited` rather than presenting mock data as live evidence.
- The final ZIP intentionally includes `.git` because the assessment requires Git history.
