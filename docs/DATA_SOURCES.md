# Data ingestion and coverage — 27 December 2026

## Source decision log

| Source | Decision / reason |
|---|---|
| OpenStreetMap via Overpass | Allowed ODbL data; 282 accepted mapped name-matched PG prospects. [Copyright](https://www.openstreetmap.org/copyright). |
| Wikidata Query Service | CC0 item coordinates; retrieved metro station features (Q928830, limited bounding boxes). [Access](https://www.wikidata.org/wiki/Help:Data_access), [copyright](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/Copyright). |
| Vonter/BBMP archive | ODbL dataset of historical municipal applications; [upstream license, data dictionary and source](https://github.com/Vonter/bbmp-trade-license). Downloaded published compressed CSV once; not a live license register. |
| OpenCity BBMP PG guidelines | [Public-domain policy and aggregate counts](https://data.opencity.in/dataset/bbmp-guidelines-to-pgs), not listing-level rents/availability. Not ingested as properties. |
| Magicbricks | [Terms](https://property.magicbricks.com/terms/terms.html) restrict reuse/automated collection; no listing scrape or redistribution. |
| NoBroker, Housing.com, My PG Hub, other directories | Public visibility is not a redistribution license; permission/API/partner feed not established, so no collection. |

## Actual retrieved snapshots

- OSM: 173 initial mapped candidates; the 27 December expanded 5 km hub query retrieved 289 city-query matches (including prior IDs), 116 new IDs, 111 accepted after excluding five obvious non-accommodation names. Two original road-name matches are also now excluded at runtime. **282 mapped prospects** across five cities.
- Wikidata: 609 station rows from five catchment-box queries (Hyderabad 58, Bengaluru 126, Gurugram 101, Delhi 275, Pune 49); overlapping boxes, not a unique national station count. All 282 mapped OSM candidates received a nearest retrieved metro distance.
- Historical BBMP archive: 953,871 source rows inspected; 32,563 PG-category application rows (all dates), 4,374 in 2026; 695 recent rows rejected by the explicit business-name/ward gate; 2,264 distinct eligible normalized name+ward combinations. Published latest 300 of those distinct combinations. This is a recent-name sample, not a representative market survey or count of operating PGs.
- Total public open-data mode: 582 candidate records (282 mapped OSM + 300 unlocated Bengaluru archive records). Zero automatic cross-source links met the exact-name+locality rule. Possible duplicates remain; do not claim 473 unique physical properties. The sample contains no verified rents, room availability, contact info, or photos.
- Synthetic mode: 75 fictional listings, always separate.

## Reproduction

```bash
python scripts/import_wikidata.py
# Download the licensed archive manually from the upstream release:
curl -L -o /tmp/trade-license.csv.gz https://github.com/Vonter/bbmp-trade-license/releases/latest/download/trade-license.csv.gz
python scripts/import_registry.py /tmp/trade-license.csv.gz
```

Archive SHA-256 recorded in the snapshot metadata. A different upstream snapshot can change counts. The importer does not publish full addresses, license payments or private applicant data. Data lives in separate JSON snapshots. The runtime join respects unknown fields, does not geocode historical business names, retains source URLs and does not infer a current license or rent. Use the data license/attribution notices in [data/NOTICE.md](../data/NOTICE.md). For production, obtain opt-in owner feeds or explicitly licensed listing offers and establish a review workflow before claiming accuracy or availability.

## Next-source feasibility (27 December 2026)

| Source | Appropriate use | Decision |
|---|---|---|
| [Overture Maps Places](https://docs.overturemaps.org/guides/places/) | Additional downloadable business/POI names, coordinates, categories and source IDs; Places theme is CDLA Permissive 2.0 / Apache 2.0. | Suitable for a separately licensed snapshot. Not a dedicated PG offer or price feed. Implemented conservative GeoJSON importer. |
| [Google Places API (New)](https://developers.google.com/maps/documentation/places/web-service/overview) | Live, licensed text/nearby searches and details (names, business status, contact, reviews, photos where available); separate Google Maps API key/billing from Gemini. | Not a bulk dataset for our Leaflet map: [Google policies](https://developers.google.com/maps/documentation/places/web-service/policies) require Google Maps for map display of Places results, restrict storage/derived content and require attribution. Place IDs can be stored under the exception. A separate compliant Google-powered view could be added if cost/terms are accepted. No Google scraping, no copied reviews, no use of Google content for training. |
| [Justdial](https://www.justdial.com/Terms-Of-Use) | Relevant PG/Hostel directory; request direct licensed partner data access. | No publicly documented general listing-reuse API verified. Its [robots.txt](https://www.justdial.com/robots.txt) excludes internal API paths for general crawlers. Public availability is not a redistribution license; no scraping or third-party scraper vendors. |
| [Mappls](https://developer.mappls.com/mapping/Place-Search/) | India-focused POI search, nearby and place details APIs. | API credentials/plan and rights to store, re-display and derive features would need agreement with provider. No ingestion without permission. |
| Housing.com, Magicbricks, NoBroker, Stanza Living, Zolo and independent PG sites | Potentially rich rent/sharing/amenity/photos but verify current terms and get written partner feed or owner authorization. | No permission established for bulk collection/republication. Do not treat third-party scrape datasets or publicly visible pages as licensed. |
| Owner-submitted/opt-in feeds | Authoritative offer-level rent by occupancy, deposit, meal policy, amenities, photos with consent, current availability, last verified time. | Highest-value next step. Build an owner intake and moderation workflow. Preserve per-field evidence, timestamps, source and permission; do not manufacture absent values. |

The [India price sheet](https://developers.google.com/maps/billing-and-pricing/pricing-india) currently lists 35,000 monthly no-charge requests for eligible India Text Search Pro SKU, then tiered charges ($9.60 per 1,000 up to its stated tier); higher-field masks may trigger other SKUs, billing eligibility and quotas matter, and prices can change. Use API restrictions, usage quotas and billing alerts before even testing. The free cap is not permission to redistribute the data. No Google API key or paid service was activated.

### Prepared Overture importer

Tested the official `overturemaps` client against the 2026-12-16.0 Places release for a small Hyderabad catchment (longitude 78.33–78.40, latitude 17.41–17.48). The workspace could not resolve Overture's S3 endpoint, so no new real Overture data was downloaded and no Overture records are counted. An export obtained via the documented official client can be imported locally:

```bash
python -m pip install overturemaps
overturemaps download --release 2026-12-16.0 --bbox=78.33,17.41,78.40,17.48 -f geojson --type=place -o /tmp/pgsweetpg-hyderabad.geojson
python scripts/import_overture.py /tmp/pgsweetpg-hyderabad.geojson --city Hyderabad --release 2026-12-16.0
```

Repeat bounded areas only as required; inspect candidate quality before committing `data/overture.json`. The importer requires an explicit PG-like name and either clearly accommodation wording or a lodging category, skips out-of-city/closed records, retains source ID/release/category, excludes contacts/ratings/private addresses and leaves rent/availability/amenities unknown. Overture and OSM/BBMP remain separately attributed source snapshots; runtime may display duplicate candidates (identity resolution still needs validation). No Overture record is counted until the real licensed file is imported.

### Expanded OpenStreetMap coverage (27 December 2026)

Five bounded Overpass queries completed successfully using 5 km radii around the existing office hubs and a 3-second interval between cities. Deduplicate OSM element IDs, preserve original city assignments, and exclude apparent road, college, cricket academy and tea-shop name matches. The new licensed snapshot is `data/osm_extended.json` (111 accepted additional IDs); the two rejected original names remain in the original provenance snapshot but are excluded from runtime. Source IDs are not physical-property de-duplication.

| City | Initial raw OSM records | New accepted OSM IDs | Current mapped prospects | Historical BBMP | Displayed prospects |
|---|---:|---:|---:|---:|---:|
| Hyderabad | 32 | 18 | 50 | 0 | 50 |
| Bengaluru | 93 | 87 | 178 | 300 | 478 |
| Gurugram | 10 | 2 | 12 | 0 | 12 |
| Delhi | 3 | 3 | 6 | 0 | 6 |
| Pune | 35 | 1 | 36 | 0 | 36 |
| Total | 173 | 111 | 282 | 300 | 582 |

Reproduce with bounded opt-in collection: `python scripts/import_osm.py --city Hyderabad --city Bengaluru --city Gurugram --city Delhi --city Pune --radius-km 5 --additional`. Do not schedule unbounded public Overpass requests; snapshot content changes over time. All mapped records have a computed distance to nearest retrieved metro station, not confirmed route distance or an amenity guarantee. No verified prices or availability have been added.

### Neighborhood feature expansion (27 December 2026)

Retrieved 1,882 raw named OSM POI rows from five bounded 2.5 km queries near the existing office hubs, with a 4-second delay between city requests. Sanitized to 1,870 city-POI rows (Delhi/Gurugram may overlap; not unique national venues). Kept only names, OSM IDs, coordinates and allowed categories; excluded private-access, disused and invalid records. No phone numbers, reviews, ratings or exact personal addresses.

| City | Accepted POI rows |
| --- | ---: |
| Hyderabad | 188 |
| Bengaluru | 457 |
| Gurugram | 212 |
| Delhi | 706 |
| Pune | 307 |
| Total | 1,870 |

137 existing mapped PG prospects now have at least one additional neighborhood feature: grocery 137, café 137, park 137, gym 135, mall 126, nightclub 67. These are **not 1,870 new PGs**. The 582 base PG count and fictional 75-record demo remain unchanged. The pipeline uses the nearest retrieved point within 2.5 km only for properties within 2 km of sampled hubs. It does not infer absence when no POI is returned. New owner offers and approved coordinate corrections are re-enriched, and old coordinate-derived features are discarded. The UI exposes OSM source links. Distances are straight-line calculations and not travel-time or venue-status guarantees.

Reproduce with `python scripts/import_neighborhood.py` (opt-in bounded requests) or `--from-dir /path/to/authorized-raw-overpass-exports`. Inspect licenses and quality before committing updated snapshots. Keep ODbL snapshots separate from private owner data.
