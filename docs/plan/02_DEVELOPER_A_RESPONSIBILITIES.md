# Developer A – Data & Science Backbone

**Mission:** Make every number ORCA shows correct, reproducible and traceable to a source.
A owns everything *deterministic*: data in, calculations, rules, evidence. No LLM logic lives in A's code.

**Owns:** `connectors/`, `catalog/`, `processing/`, `engines/`, `quality_gate/`, `db/`, `data/`, `docs/data_sources.md`

## What A delivers to B (the interface)

B never calls raw data or formulas directly. A exposes plain Python functions (registered as LLM tools by B) that take and return JSON matching `contracts/schemas/`:

| Function | Returns |
|---|---|
| `get_ocean_conditions(lat, lon, time)` | Waves, swell, currents, SST, chlorophyll + evidence objects |
| `get_weather_hazards(lat, lon, time)` | Wind, rain, visibility, active IMD/INCOIS warnings + evidence |
| `compute_risk(lat, lon, time)` | Risk level, score, contributing factors, whether an official warning overrode it |
| `compute_pfz(bbox, time)` | PFZ suitability grid/polygons + confidence |
| `check_geofence(lat, lon)` / `check_route_geofence(path)` | Inside/outside restricted zones, which zone |
| `compute_route(start, end, time)` | A* path, distance, cost breakdown, hazards avoided |
| `run_quality_gate(evidence_list)` | Freshness, coverage, conflicts, uncertainty flags |

## Task list

### Phase 0 – Contracts & setup (Nov 30 – Dec 2)
- [ ] With B: finalise all files in `contracts/` (especially `evidence.schema.json` and `engine_io.schema.json`)
- [ ] Docker Compose: PostgreSQL + PostGIS + Redis running; Alembic baseline migration
- [ ] Register each data source in `source_registry.py` (access method, licence, update frequency)
- [ ] Verify real access to each source; list which need API keys/registration (do this first – access delays are the biggest risk)

### Phase 1 – First connectors (Dec 3 – Dec 9)
- [ ] `base_connector.py` (fetch → normalise → store → emit evidence metadata)
- [ ] **INCOIS** connector (waves, currents, SST, PFZ advisory) – first end-to-end source
- [ ] **IMD** connector (weather + warnings)
- [ ] `normaliser.py`: units, CRS, UTC ↔ IST
- [ ] `point_extractor.py`: value at (lat, lon, time) from NetCDF/xarray
- [ ] Commit small frozen datasets to `data/fixtures/` so demo works offline
- [ ] Ship `get_ocean_conditions` and `get_weather_hazards` (real or fixture-backed) to B by **Dec 9**

### Phase 2 – Engines & evidence (Dec 10 – Dec 16)
- [ ] `geofence_engine.py` + GeoJSON zones in `data/geofences/`
- [ ] `distance_engine.py`
- [ ] `risk_engine.py` driven by `rules/risk_thresholds.yaml`; **official warnings always override** (`warning_precedence.yaml`)
- [ ] `pfz_engine.py` (chlorophyll, SST, thermal-front gradient, sea state, time of day); output labelled "suitability, not fish presence"
- [ ] Quality gate: `freshness.py`, `coverage.py`, `conflict_detector.py`, `provenance.py`
- [ ] **Copernicus Marine** and **GEBCO** connectors
- [ ] Unit tests for every engine with hand-calculated expected values

### Phase 3 – Routing & integration (Dec 17 – Dec 23)
- [ ] `route_astar.py`: cost = distance + wave/current penalty + hazard penalty; hard-block geofenced cells
- [ ] Fallback logic: if a source is stale/missing, use backup dataset and flag it in evidence
- [ ] MOSDAC / NOAA fallback connectors (only if time allows)
- [ ] Integration fixes with B; performance pass (cache hot queries in Redis)
- [ ] `docs/data_sources.md` complete (limits: cloud gaps, resolution, update lag)

### Phase 4 – Testing & rehearsal (Dec 24 – Dec 31)
- [ ] Write A's half of `evaluation/scenarios.yaml` (risk, PFZ, route, geofence, stale-data cases)
- [ ] Controlled scenario testing; fix engine bugs only
- [ ] Freeze fixtures for demo day; document how to refresh them
- [ ] Prepare to explain every formula and threshold in the presentation

## Definition of done (A)
- Every engine output includes inputs used, source, timestamp and a plain-language reason
- Same input → same output (deterministic, unit-tested)
- App works with `data/fixtures/` when internet or an API is down
- Thresholds are in YAML, labelled "proposed – requires validation" (as in the deck)

## Key risks for A
| Risk | Response |
|---|---|
| A source needs registration or has no usable API | Use fixtures + document the limitation; don't block B |
| Conflicting sources | Conflict detector flags it; never silently pick one |
| Sentinel/optical cloud gaps | Fall back to complementary dataset, mark lower confidence |
| Time sink on perfect data | Get one source fully working before adding the next |

## Optional stretch (only if ahead of schedule)
Satellite-to-AIS vessel verification from the reference doc (Sentinel-1 + Global Fishing Watch + YOLO). Not in the current deck scope, and Global Fishing Watch's API is non-commercial – check licensing first.
