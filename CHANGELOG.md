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

### Known limitations
- Real rents, room availability, reviews and photos are not yet verified; mapped prospects are not confirmed inventory.
- Straight-line distances only; no traffic estimates or live commute routing.
- LLM integration requires a key and has not been tested with live credentials.
- CI execution and deployed browser validation must be confirmed; deployment and DNS remain pending.
