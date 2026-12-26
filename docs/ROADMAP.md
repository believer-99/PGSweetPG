# Implementation and research roadmap

The objective is a map-first PG decision engine, not a chatbot-only directory. Scope: Hyderabad, Bengaluru, Gurugram, Delhi, Pune.

Status legend: [x] implemented in MVP; [ ] future or unverified. A checked box does **not** imply production readiness.

## MVP
- [x] City and job-hub selection; map-click custom workplace pin.
- [x] Leaflet map with ranked listing pins and synchronized detail views.
- [x] Rent, eligibility, room type, distance, amenity and neighborhood filters.
- [x] Natural-language query extraction (rules fallback); optional LLM integration implemented, live provider test pending.
- [x] Hard constraint enforcement including explicit handling of unknown values.
- [x] Explainable weighted utility, missing-value penalties, configurable weights and sorting.
- [x] Compare candidates and adapt preference weights from pairwise feedback.
- [x] Source links, ODbL attribution, clear distinction between synthetic data and real map prospects.
- [x] Automated ranking and API tests.
- [x] End-to-end browser smoke test and CI workflow implemented.
- [x] Local Chromium desktop/mobile smoke checks passed (26 December 2026).
- [x] Confirm GitHub Actions run and validate deployed browser search, map tiles, and details.
- [ ] Live LLM provider validation.
- [x] Public deployment on Vercel.
- [x] Configure custom domain DNS and verify HTTPS.

- [x] Neon marketplace layout: search + quick filters above, advanced sidebar and mobile disclosure.

## Data pipeline
- [x] Owner-authorized single room-category offer intake, moderation and separate public snapshot (production migration required). Multi-offer grouping and partner feeds remain future work.
- [x] Attribute-level evidence, expiry and moderator conflict checks.
- [x] Review-only cross-source entity-resolution candidates; real labeled evaluation remains pending.
- [x] Licensed neighborhood POI features (bounded straight-line proximity); real travel time remains pending.

## Applied ML
- [x] Opt-in private paired comparison storage and city/dataset-specific models. Actual user-stratified research evaluation remains pending.
- [ ] Compare static weighting, preference learning, deterministic rent/distance baselines and a learned ranker.
- [x] Synthetic learning curves, NDCG@5/10, held-out pair agreement and strict-constraint audit; real-user shortlist interactions remain pending.
- [ ] Calibrate reliability and uncertainty; ablate penalty terms and conduct cold start experiments.
- [x] Test active versus random pair selection on synthetic profiles, including noisy-label scenario.
- [ ] Add grounded, source-cited review and property Q&A only when appropriate evidence is available.

## Deployment
- [x] Vercel FastAPI deployment path documented (personal/non-commercial Hobby tier).
- [x] Import GitHub repo into Vercel, deploy and verify live URL.
- [ ] Configure secrets server-side; protect API against abuse before exposing public endpoints.
- [x] Attach `pgsweetpg.ash99.dev` to Vercel project.
- [x] Configure the Cloudflare DNS record and verify custom-domain HTTPS.
