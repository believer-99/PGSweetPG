# PGSweetPG — PG discovery MVP

A map-first, personalized discovery prototype for Hyderabad, Bengaluru, Gurugram, Delhi and Pune. Try the [hosted MVP](https://pgsweetpg.ash99.dev). This is a research prototype, not a verified accommodation marketplace. The neon `PGSweetPG` interface groups search and quick filters in the header, advanced filters in the sidebar, and ranked cards alongside a dark map.

## Run locally (Python 3.12 recommended)

```bash
git clone https://github.com/believer-99/PGSweetPG.git
cd PGSweetPG
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000. No API key is needed. Toggle **Open-data prospects** in the header to explore 582 candidate records (282 mapped, 300 historical and unlocated). Use the example queries or click the map to select a custom office location. All five cities contain 15 clearly marked fictional records for testing. Click a property, save it, and use **Shortlist** to compare an automatically suggested informative pair or select two current matches manually and update your ranking weights. Guests have session-only shortlist and weights. Optional signed-in profiles can persist saved preferences, queries and shortlisted properties; see [account setup](docs/ACCOUNTS.md). Leaflet is bundled under its included license; internet access is required for the basemap tiles. Browser tile requests use the OSM standard tile service for modest local interactive use, subject to its policy; configure another licensed tile provider for production. If the basemap is unavailable, pins still plot on the Leaflet map; if Leaflet fails to load there is a schematic offline coordinate view.

### Gemini-powered assistant (optional)

The default is the offline rules parser. To enable Gemini locally:

```bash
read -rsp "Gemini API key: " GEMINI_API_KEY; echo
export GEMINI_API_KEY
export GEMINI_MODEL=gemini-3.1-flash-lite   # select a model supported by your key
uvicorn main:app --reload
```

On Vercel, set `GEMINI_API_KEY` and a **private** `AI_ACCESS_CODE` of at least 24 characters in the project's Production Environment Variables, then redeploy. The access code (not the key) unlocks the AI assistant for a browser session. Never commit either secret or embed it in client code. The public app uses the local parser. See [deployment and safety notes](docs/DEPLOYMENT.md).

The model emits a validated preference patch and a bounded UI action, not listing facts. The assistant dock can show top-N, restore all matches, highlight/open ranked properties, fit map pins and center on work; the server resolves actions against current results. Manual controls stay accessible while chatting. Unknown office locations require the map picker. The server ranks the active dataset and generates grounded replies with source/unknown-data caveats; follow-up questions modify current filters. An invalid or unavailable model falls back to local rules. Gemini requests are mocked in tests; a real API key and model entitlement must be verified separately. An OpenAI-compatible adapter is also available. Queries and non-coordinate preferences may be transmitted to the configured model provider after unlocking; do not include sensitive details.

## User accounts

Optional Supabase Auth and per-user PostgreSQL storage with RLS: follow [docs/ACCOUNTS.md](docs/ACCOUNTS.md) and apply the migration. Sign-in, saved preferences, shortlist and opt-in search history are implemented; email confirmation/SMTP and a real hosted test require provider setup. Guest mode is unchanged.

Community enrichment: signed-in users submit field-level changes (rent, deposit, amenities, vacancy and map corrections) for moderator approval. Approved, fresh facts update the map, filters and personalized rankings without altering licensed snapshots. The moderation desk also offers review-only fuzzy entity-resolution candidates. Apply [migration and moderation setup](docs/CONTRIBUTIONS.md) after accounts.

## Data and import

- `data/demo.json`: 75 reproducible, fictional examples across five cities. Rent, pins, features and nearby distances are synthetic, not real facts.
- `data/osm.json`: 173 initial named map prospects imported on 26 December 2026 (Hyderabad 32, Bengaluru 93, Gurugram 10, Delhi 3, Pune 35); no unverified listings are mixed into the demo mode. OSM records are name-matched prospects, not owner-confirmed inventory. Price, availability, eligibility and facilities remain unknown unless present in authorized evidence.
- `data/registry_bengaluru.json`: 300 historical BBMP business-name/ward records from a licensed archive, with no geocoding or verified availability.
- `data/osm_extended.json`: 111 additional name-matched prospects from expanded 5 km hub radii on 27 December 2026. Two obvious road-name matches in the initial snapshot are excluded at runtime. Total 282 mapped prospects.
- `data/metro_wikidata.json`: 609 station rows across five overlapping city catchments; nearest retrieved metro distances augment 282 map prospects.
- [Data provenance and import decisions](docs/DATA_SOURCES.md) explains the source licensing, counts, bounded collection, exclusions and reproduction. Candidate counts are not unique operational PG counts.
- With internet access and an actual project contact email, run a small, one-shot query:

```bash
python scripts/import_osm.py --city Hyderabad --contact 'your-project-contact@example.com'
# Inspect the resulting JSON before sharing it. Repeat for another city only as needed.
```

This queries selected OSM nodes/ways/relations in bounded job-hub neighborhoods via Overpass, using explicit name patterns (PG, paying guest, co-living, working-professional hostel). It stores original OSM links and timestamps, skips private contact details and does not scrape Google Maps, Justdial or proprietary sites. OSM data coverage is incomplete and cannot establish that each candidate is actually a PG. OSM data © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright. Keep attribution and comply with applicable share-alike obligations for derived databases. Respect Overpass usage limits and public service policies; no recurring bulk jobs. For production use a suitable data provider or self-hosted service. OSM tile usage policy: https://operations.osmfoundation.org/policies/tiles/. For other websites use only properly licensed or explicitly permitted sources. The initial Hyderabad query covers a 2 km radius around HITEC City; the four other cities cover selected 3 km job-hub radii, not entire municipal areas.

An owner/partner CSV importer is a good next step; real rent/amenity/photo coverage is the launch blocker. The runtime attempts conservative exact normalized name/locality links (none in this snapshot); no trained entity-resolution model yet.

## Research core: active personalized ranking

The ranking pipeline separates hard constraints from soft priorities, measures feature-level contribution and uncertainty, updates a user's nonnegative weights using projected logistic gradient descent on explicit pairwise choices, and chooses the next informative pair using a Fisher-information criterion. Unknown values never form evidence of preference in the update. See [methodology and results](docs/RECOMMENDER.md) and [machine-readable evaluation](docs/evaluation.json).

Reproduce: `python scripts/evaluate_ranker.py`. Across 100 synthetic users, eight active comparisons improved mean NDCG@5 from 0.9519 (static weights) to 0.9783 and held-out pair agreement from 0.7683 to 0.8353. Random comparisons are a separate baseline. This is a deliberately controlled synthetic oracle experiment, not real-world validation or a trained production model.

## Project layout

- `main.py`: FastAPI service, config, search, query parsing, grounded chat, active pair selection, feedback.
- `engine.py`: feature computation, filters, explainable scores, active pair selection and pairwise update.
- `static/`: responsive web interface, map, detail, filters and comparison view.
- `scripts/`: repeatable demo generation, licensed imports and evaluation.
- `tests/`: unit tests.

Run tests: `python -m unittest discover -s tests -v`. GitHub Actions and the Chromium smoke test are configured. See [local setup, CI, deployment and custom-domain guide](docs/DEPLOYMENT.md) for more details.

## Deliberate limitations / next steps

- 582 open-data candidate records shipped, including 282 mapped prospects and 300 historical registry records, but not verified inventory. No real rents, accommodation photos, reviews, or confirmed availability are supplied. The open-map dataset is separate from demo data.
- No true route or commute-time calculation; all office distances are straight-line. Neighborhood distances in demo are fictional; open-data mode only includes nearest retrieved metro distances.
- No address geocoder; select common business hubs or place a point on the map.
- Guest sessions are not persistent. Optional Supabase auth requires provider setup; no booking, payment, owner outreach or automated scraping of restricted sites.
- Optional LLM query extraction and grounded conversational filtering, not a general conversational agent. The ranking is interpretable and has a synthetic evaluation; real-user evaluation is next.
- Prototype only; not production hardened. Vercel deployment and HTTPS on the custom domain were verified on 27 December 2026; ongoing uptime is not guaranteed.


## Owner offers, neighborhood evidence and private learning

Apply [003 owner listing migration](supabase/migrations/003_owner_listings.sql) and [004 opt-in personalization migration](supabase/migrations/004_personalization.sql) after the existing migrations. The new owner workspace, consented model storage and feature availability probes require no service key. See [owner workflow](docs/OWNERS.md), [personalization and evaluation](docs/PERSONALIZATION.md) and [data expansion](docs/DATA_SOURCES.md). Live listings include independently attributed source candidates and approved owner offers. The 1,870 retrieved neighborhood POI city-rows enrich 137 mapped candidates; they are not PG offers.
