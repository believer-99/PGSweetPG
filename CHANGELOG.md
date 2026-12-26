# Changelog

## Unreleased — PGSweetPG MVP

- Five-city map discovery: Hyderabad, Bengaluru, Gurugram, Delhi and Pune.
- OpenStreetMap import of 173 unconfirmed, named accommodation prospects; separate 75-record synthetic demo dataset.
- Natural-language preference extraction with optional LLM and local rule fallback.
- Hard constraints, weighted multi-objective scoring, missing-information penalties and configurable sorting.
- Property details, shortlist, and pairwise feedback that adjusts ranking weights.
- FastAPI backend, bundled Leaflet frontend, automated backend and API tests.

- Local environment setup guide, GitHub Actions and deterministic Chromium smoke checks.
- Python 3.12 deployment configuration and `/api/health`; Vercel import and DNS instructions.
- Actual Chromium desktop/mobile smoke checks passed locally; fixed map pin clipping after responsive viewport changes.

- Neon lime/violet marketplace design with top search and quick filters, sidebar preferences and mobile filter disclosure.
- Production Vercel Hobby deployment linked to GitHub main; backend, GitHub Actions and live browser checks passed.
- Custom domain configured at Cloudflare and verified on Vercel; HTTPS certificate issued and public homepage and health endpoint validated on 27 December 2026.

- Gemini structured preference patches, private demo access and grounded conversational search.
- Licensed historical Bengaluru trade-license sample (300 candidates) and Wikidata metro distances for map prospects.
- Active pair selection, projected pairwise learning, per-feature score explanations, and reproducible synthetic ranking benchmark.

- Standardized PGSweetPG capitalization; nonmodal assistant dock with synchronized ranked results, map controls and explicit top-N/focus/sort actions.
- Optional Supabase Auth, RLS-scoped private profiles, remembered query/result history and durable shortlist; migrations and setup guide.
- Expanded bounded OpenStreetMap coverage: 111 additional accepted IDs; removed two apparent road-name matches from runtime. 282 mapped + 300 historical candidates.
- Added Overture Places import adapter and data/API licensing feasibility documentation (no Overture snapshot retrieved in the workspace).

### Known limitations
- Real rents, room availability, reviews and photos are not yet verified; mapped prospects are not confirmed inventory.
- Straight-line distances only; no traffic estimates or live commute routing.
- LLM integration requires a key and has not been tested with live credentials.
- Production is live with the deterministic parser; the full automated hosted smoke test could not run through the workspace proxy, but the deployed browser search, map and detail checks passed. Custom-domain HTTPS is active; ongoing uptime is not guaranteed.
