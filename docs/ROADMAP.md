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
- [ ] Configure custom domain DNS and verify HTTPS.

- [x] Neon marketplace layout: search + quick filters above, advanced sidebar and mobile disclosure.

## Data pipeline
- [ ] Add licensed partner/owner ingestion and normalized room-level offers; distinguish rent, deposit, availability and freshness.
- [ ] Add attribute-level evidence, source policies, review/expiry metadata and conflict reconciliation.
- [ ] Cross-source entity resolution baseline and evaluation (no source assumed authorized).
- [ ] Actual travel-time and neighborhood POI features from licensed sources.

## Applied ML
- [ ] Collect consented paired preferences / ranked judgments; separate train and held-out users.
- [ ] Compare static weighting, preference learning, deterministic rent/distance baselines and a learned ranker.
- [ ] Measure NDCG@K, pairwise prediction accuracy, constraint violations and user interactions to reach a shortlist.
- [ ] Calibrate reliability and uncertainty; ablate penalty terms and conduct cold start experiments.
- [ ] Test active preference elicitation (uncertainty/information gain) against random pairs.
- [ ] Add grounded, source-cited review and property Q&A only when appropriate evidence is available.

## Deployment
- [x] Vercel FastAPI deployment path documented (personal/non-commercial Hobby tier).
- [x] Import GitHub repo into Vercel, deploy and verify live URL.
- [ ] Configure secrets server-side; protect API against abuse before exposing public endpoints.
- [x] Attach `pgsweetpg.ash99.dev` to Vercel project.
- [ ] Add the project-specific Cloudflare DNS record and verify custom-domain HTTPS.
