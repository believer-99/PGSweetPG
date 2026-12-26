# Data ingestion and coverage — 27 December 2026

## Source decision log

| Source | Decision / reason |
|---|---|
| OpenStreetMap via Overpass | Allowed ODbL data; existing 173 mapped name-matched PG prospects. [Copyright](https://www.openstreetmap.org/copyright). |
| Wikidata Query Service | CC0 item coordinates; retrieved metro station features (Q928830, limited bounding boxes). [Access](https://www.wikidata.org/wiki/Help:Data_access), [copyright](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/Copyright). |
| Vonter/BBMP archive | ODbL dataset of historical municipal applications; [upstream license, data dictionary and source](https://github.com/Vonter/bbmp-trade-license). Downloaded published compressed CSV once; not a live license register. |
| OpenCity BBMP PG guidelines | [Public-domain policy and aggregate counts](https://data.opencity.in/dataset/bbmp-guidelines-to-pgs), not listing-level rents/availability. Not ingested as properties. |
| Magicbricks | [Terms](https://property.magicbricks.com/terms/terms.html) restrict reuse/automated collection; no listing scrape or redistribution. |
| NoBroker, Housing.com, My PG Hub, other directories | Public visibility is not a redistribution license; permission/API/partner feed not established, so no collection. |

## Actual retrieved snapshots

- OSM: 173 mapped candidates across five cities (existing snapshot).
- Wikidata: 609 station rows from five catchment-box queries (Hyderabad 58, Bengaluru 126, Gurugram 101, Delhi 275, Pune 49); overlapping boxes, not a unique national station count. All 173 mapped OSM candidates received a nearest retrieved metro distance.
- Historical BBMP archive: 953,871 source rows inspected; 32,563 PG-category application rows (all dates), 4,374 in 2026; 695 recent rows rejected by the explicit business-name/ward gate; 2,264 distinct eligible normalized name+ward combinations. Published latest 300 of those distinct combinations. This is a recent-name sample, not a representative market survey or count of operating PGs.
- Total public open-data mode: 473 candidate records (173 mapped OSM + 300 unlocated Bengaluru archive records). Zero automatic cross-source links met the exact-name+locality rule. Possible duplicates remain; do not claim 473 unique physical properties. The sample contains no verified rents, room availability, contact info, or photos.
- Synthetic mode: 75 fictional listings, always separate.

## Reproduction

```bash
python scripts/import_wikidata.py
# Download the licensed archive manually from the upstream release:
curl -L -o /tmp/trade-license.csv.gz https://github.com/Vonter/bbmp-trade-license/releases/latest/download/trade-license.csv.gz
python scripts/import_registry.py /tmp/trade-license.csv.gz
```

Archive SHA-256 recorded in the snapshot metadata. A different upstream snapshot can change counts. The importer does not publish full addresses, license payments or private applicant data. Data lives in separate JSON snapshots. The runtime join respects unknown fields, does not geocode historical business names, retains source URLs and does not infer a current license or rent. Use the data license/attribution notices in [data/NOTICE.md](../data/NOTICE.md). For production, obtain opt-in owner feeds or explicitly licensed listing offers and establish a review workflow before claiming accuracy or availability.
