# Architecture and implementation notes

```mermaid
flowchart LR
    A[Authorized data sources] --> B[Ingestion and normalization]
    B --> C[JSON candidate store]
    U[User query and interactive filters] --> P[LLM or rule preference parser]
    P --> F[Hard filters]
    C --> F
    F --> R[Uncertainty-aware weighted ranker]
    R --> V[Map and ranked cards]
    V --> Q[Pairwise comparison]
    Q --> W[Projected preference update]
    W --> R
```

## Components

- `engine.py`: canonical cities and known hub coordinates, preference normalization, deterministic text parsing, three-valued constraints, Haversine feature computation, ranking, pairwise gradient update.
- `main.py`: FastAPI `/api/config`, `/api/parse`, `/api/search`, `/api/feedback`. Optional LLM extraction is server-side; API output is normalized and allowlisted. The model never supplies listing facts.
- `static/`: Leaflet map, map-click workplace selection, search controls, filter chips, ranking sliders, property details and comparison. A selector separates OSM prospects from synthetic demos.
- `scripts/`: reproducible fictional seed and bounded one-shot OSM candidate import.
- `data/`: source-linked OSM prospect table and synthetic demos; see NOTICE.md for provenance and license.
- `tests/`: unit and API integration tests.

## Ranking
For active dimensions, normalize nonnegative weights and calculate a weighted utility. Rent, straight-line distance, amenities, lifestyle proximity and information coverage are modeled as separate dimensions. Unknown hard requirements are excluded unless the user opts into unconfirmed results. Actual violations are always excluded.

Missing features are cautiously imputed, and weighted missingness plus unconfirmed hard requirements reduce the ranking utility. The displayed score is not a probability of satisfaction or a trust rating. Information coverage is not verification. The user can sort independently by rent or distance.

Pairwise preference update: given a preferred listing A and rejected B, use comparable feature differences d, predict P(A > B) = sigmoid(w·d), update w by a step proportional to (1-P)·d, project onto nonnegative weights and normalize. Unknown attributes are skipped. Model state is session-only; no empirical improvement is asserted.

## Planned production changes
A persistent source-aware database, per-offer property model, routing service, owner/partner data enrichment, login/session persistence, monitoring and abuse protection. The MVP deliberately does not introduce unnecessary service boundaries.
