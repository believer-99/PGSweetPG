# PGSweetPG — PG discovery MVP

A map-first, personalized discovery prototype for Hyderabad, Bengaluru, Gurugram, Delhi and Pune. Try the [hosted MVP](https://pgsweetpg.ash99.dev). This is a research prototype, not a verified accommodation marketplace. The neon `PGSWeetPG` interface groups search and quick filters in the header, advanced filters in the sidebar, and ranked cards alongside a dark map.

## Run locally (Python 3.12 recommended)

```bash
git clone https://github.com/believer-99/PGSweetPG.git
cd PGSweetPG
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000. No API key is needed. Toggle **OSM prospects** in the header to explore the 173 initial real map records. Use the example queries or click the map to select a custom office location. All five cities contain 15 clearly marked fictional records for testing. Click a property, save it, and use **Shortlist** to compare two properties and update your ranking weights. The app does not store user sessions across reloads. Leaflet is bundled under its included license; internet access is required for the basemap tiles. Browser tile requests use the OSM standard tile service for modest local interactive use, subject to its policy; configure another licensed tile provider for production. If the basemap is unavailable, pins still plot on the Leaflet map; if Leaflet fails to load there is a schematic offline coordinate view.

### Optional LLM parser

```bash
export OPENAI_API_KEY='your-key'
export OPENAI_MODEL='gpt-4o-mini'   # or a compatible configured model
uvicorn main:app --reload
```

Use your own supported OpenAI-compatible credentials/model; the key is server-side, never put it into static JavaScript. The server sends the search text to your selected provider; do not include sensitive details. When credentials are not configured or a provider call fails, the local rules parser is used. The provider request has not been validated with a live key. API output is allowlisted and validated; it is never used to invent property records, prices or coordinates. Queries update existing filters rather than always resetting them. The rules parser is deliberately limited to common phrases and known office areas; the map office picker handles other locations.

## Data and import

- `data/demo.json`: 75 reproducible, fictional examples across five cities. Rent, pins, features and nearby distances are synthetic, not real facts.
- `data/osm.json`: 173 initial named map prospects imported on 26 December 2026 (Hyderabad 32, Bengaluru 93, Gurugram 10, Delhi 3, Pune 35); no unverified listings are mixed into the demo mode. OSM records are name-matched prospects, not owner-confirmed inventory. Price, availability, eligibility and facilities remain unknown unless present in authorized evidence.
- With internet access and an actual project contact email, run a small, one-shot query:

```bash
python scripts/import_osm.py --city Hyderabad --contact 'your-project-contact@example.com'
# Inspect the resulting JSON before sharing it. Repeat for another city only as needed.
```

This queries selected OSM nodes/ways/relations in bounded job-hub neighborhoods via Overpass, using explicit name patterns (PG, paying guest, co-living, working-professional hostel). It stores original OSM links and timestamps, skips private contact details and does not scrape Google Maps, Justdial or proprietary sites. OSM data coverage is incomplete and cannot establish that each candidate is actually a PG. OSM data © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright. Keep attribution and comply with applicable share-alike obligations for derived databases. Respect Overpass usage limits and public service policies; no recurring bulk jobs. For production use a suitable data provider or self-hosted service. OSM tile usage policy: https://operations.osmfoundation.org/policies/tiles/. For other websites use only properly licensed or explicitly permitted sources. The initial Hyderabad query covers a 2 km radius around HITEC City; the four other cities cover selected 3 km job-hub radii, not entire municipal areas.

An owner/partner CSV importer is a good next step; real rent/amenity/photo coverage is the launch blocker. The import script currently uses only name matching; no cross-source entity-resolution training yet.

## Research core

`engine.py` implements a transparent baseline and experimental online preference update:

1. Hard filters first, using a three-valued logic: true, false, unknown. Unknown hard constraints are excluded by default. They may be included only by opting in, with a penalty and disclosure; a known violation is always excluded.
2. Feature utilities: rent affordability, Haversine straight-line proximity, desired amenity satisfaction, nearby-place distances and attribute coverage. Missing attributes use cautious imputation. Coverage is not verification or calibrated reliability.
3. Weighted sum plus uncertainty penalty: for active features, normalize user weights, calculate the weighted utility, subtract `0.15 * missing feature weight fraction` and `0.08 * unconfirmed hard constraint count`, and clip to [0,1]. The score is a ranking utility, not a probability or percent compatibility. Scores depend on preferences and are not globally comparable.
4. Pairwise learning: one projected-gradient update from a user's explicit A-over-B choice. For feature difference d, estimate P(A > B)=sigmoid(w · d), update w += learning_rate*(1-P)*d, clip to nonnegative weights, and re-normalize. Missing feature comparisons are skipped. No training dataset or measured improvement claimed.

Research hypothesis: uncertainty-aware preference learning improves top-k satisfaction while reducing the number of interactions required to identify a shortlist. Evaluate against rent/distance sorts and static weighted ranking using consented, human-rated real listings, held-out users, NDCG@k, pairwise accuracy and number of comparison interactions. Synthetic data only demonstrates functionality; it cannot validate research claims.

## Project layout

- `main.py`: FastAPI service, config, search, query parsing, feedback.
- `engine.py`: feature computation, filters, scoring and pairwise update.
- `static/`: responsive web interface, map, detail, filters and comparison view.
- `scripts/`: repeatable demo generation and authorized OSM import.
- `tests/`: unit tests.

Run tests: `python -m unittest discover -s tests -v`. GitHub Actions and the Chromium smoke test are configured. See [local setup, CI, deployment and custom-domain guide](docs/DEPLOYMENT.md) for more details.

## Deliberate limitations / next steps

- 173 real OSM map prospects shipped, but not verified inventory. No real rents, accommodation photos, reviews, or confirmed availability are supplied. The open-map dataset is separate from demo data.
- No true route or commute-time calculation; all office distances are straight-line. Neighborhood distances in demo are fictional; OSM import leaves them unknown.
- No address geocoder; select common business hubs or place a point on the map.
- No login, durable session persistence, booking, payment, owner outreach or automated scraping of restricted sites.
- Optional LLM query extraction, not a general conversational agent. Research ranking is an interpretable baseline; real preference data and training/evaluation are next.
- Prototype only; not production hardened. Vercel deployment and HTTPS on the custom domain were verified on 27 December 2026; ongoing uptime is not guaranteed.
