# ORCA – Repository File Structure

**Project:** ORCA – Marine Ecosystem Reasoning with Collaborative Agents
**Team:** Developer A (Data & Science Backbone) · Developer B (Agents & Experience)
**Layout:** single monorepo, Docker Compose for local run.

Ownership tags: **[A]** = Developer A owns · **[B]** = Developer B owns · **[A+B]** = shared (changes need both to review).

```
orca/
├── README.md                          [A+B]  Setup, run, demo steps
├── docker-compose.yml                 [A+B]  postgres/postgis, redis, backend, frontend
├── .env.example                       [A+B]  API keys & URLs (never commit .env)
├── Makefile                           [A+B]  make dev / test / seed / lint
│
├── contracts/                         [A+B]  ★ Frozen by Dec 2 – single source of truth
│   ├── openapi.yaml                          REST API between frontend and backend
│   ├── schemas/
│   │   ├── query_request.json                User query + language + optional location
│   │   ├── intent.schema.json                Parsed intent (what / where / when)
│   │   ├── evidence.schema.json              Source, timestamp, freshness, coverage, confidence
│   │   ├── engine_io.schema.json             Input/output for every engine (risk, PFZ, route…)
│   │   └── final_response.schema.json        Answer + map layers + risk + PFZ + route + evidence
│   └── sample_payloads/                      Example JSON for every schema (used as mocks)
│
├── backend/
│   ├── pyproject.toml                 [A+B]
│   ├── app/
│   │   ├── main.py                    [B]    FastAPI app, routers, CORS
│   │   ├── config.py                  [A+B]  Settings loader
│   │   │
│   │   ├── api/                       [B]    HTTP layer
│   │   │   ├── routes_chat.py                POST /query, streaming responses
│   │   │   ├── routes_map.py                 GET layers / geofences
│   │   │   ├── routes_evidence.py            GET evidence for an answer
│   │   │   └── routes_health.py              Health + data-freshness status
│   │   │
│   │   ├── supervisor/                [B]    ORCA Supervisor
│   │   │   ├── intent_parser.py              Intent, location, time extraction
│   │   │   ├── planner.py                    Decides which agents/tools to call
│   │   │   ├── orchestrator.py               Runs agents, handles failures/fallbacks
│   │   │   └── response_assembler.py         Builds final_response from agent outputs
│   │   │
│   │   ├── agents/                    [B]    Specialist agents (thin LLM wrappers over A's tools)
│   │   │   ├── base_agent.py
│   │   │   ├── data_acquisition_agent.py
│   │   │   ├── ocean_ecosystem_agent.py
│   │   │   ├── weather_hazard_agent.py
│   │   │   ├── geospatial_agent.py
│   │   │   └── decision_risk_route_agent.py
│   │   │
│   │   ├── llm/                       [B]    LLM access
│   │   │   ├── client.py                     Tool-calling LLM client
│   │   │   ├── tool_registry.py              Registers A's engines/connectors as callable tools
│   │   │   └── prompts/                      System prompts per agent (versioned .md files)
│   │   │
│   │   ├── i18n/                      [B]    Multilingual + voice backend
│   │   │   ├── translate.py
│   │   │   └── speech.py                     STT / TTS adapters
│   │   │
│   │   ├── tools/                     [A]    Public facade: the 7 functions B calls (added Dec 5)
│   │   │   ├── __init__.py                   get_ocean_conditions, get_weather_hazards, compute_*, check_*, run_quality_gate
│   │   │   ├── common.py, ocean.py, weather.py, stubs.py
│   │   ├── connectors/                [A]    Data acquisition (one file per source)
│   │   │   ├── base_connector.py             Common interface: fetch → normalise → store
│   │   │   ├── incois_connector.py           Ocean State Forecast, PFZ advisories
│   │   │   ├── mosdac_connector.py           ISRO / MOSDAC
│   │   │   ├── imd_connector.py              Weather & warnings
│   │   │   ├── copernicus_marine_connector.py
│   │   │   ├── open_meteo_connector.py       Wind / gusts / rain / visibility (added Dec 5)
│   │   │   ├── gebco_connector.py            Bathymetry
│   │   │   └── noaa_nasa_connector.py        Fallback / complementary datasets
│   │   │
│   │   ├── catalog/                   [A]    Data catalogue
│   │   │   ├── stac_catalog.py               STAC items for stored datasets
│   │   │   └── source_registry.py            Source metadata, licences, update frequency
│   │   │
│   │   ├── processing/                [A]    Normalisation
│   │   │   ├── netcdf_reader.py              xarray loaders
│   │   │   ├── normaliser.py                 Units, CRS, time zones (UTC ↔ IST)
│   │   │   └── point_extractor.py            Value at (lat, lon, time)
│   │   │
│   │   ├── engines/                   [A]    Deterministic engines (no LLM inside)
│   │   │   ├── risk_engine.py                Operational-risk score
│   │   │   ├── pfz_engine.py                 PFZ suitability (chl, SST, fronts, sea state)
│   │   │   ├── geofence_engine.py            Restricted zones, EEZ, official boundaries
│   │   │   ├── distance_engine.py            Haversine / geodesic distance
│   │   │   ├── route_astar.py                A* with wave/current/hazard cost
│   │   │   └── rules/                        YAML/JSON thresholds & precedence rules
│   │   │       ├── risk_thresholds.yaml
│   │   │       └── warning_precedence.yaml
│   │   │
│   │   ├── quality_gate/              [A]    Evidence & quality checks
│   │   │   ├── freshness.py
│   │   │   ├── coverage.py
│   │   │   ├── conflict_detector.py          Disagreeing sources
│   │   │   └── provenance.py                 Builds evidence objects
│   │   │
│   │   └── db/                        [A]
│   │       ├── models.py                     SQLAlchemy / GeoAlchemy2 models
│   │       ├── session.py
│   │       └── migrations/                   Alembic
│   │
│   └── tests/
│       ├── unit/engines/              [A]    Risk, PFZ, geofence, A* test cases
│       ├── unit/connectors/           [A]    Recorded-response (mock) tests
│       ├── unit/supervisor/           [B]    Intent parsing, planning
│       ├── unit/agents/               [B]
│       └── integration/               [A+B]  End-to-end query → response
│
├── frontend/                          [B]
│   ├── package.json
│   ├── next.config.js
│   ├── tailwind.config.ts
│   └── src/
│       ├── app/                              Next.js pages (chat, map, settings)
│       ├── components/
│       │   ├── chat/                         ChatWindow, MessageBubble, VoiceButton
│       │   ├── map/                          MapView (MapLibre), LayerToggle, RouteLayer, PFZLayer
│       │   ├── evidence/                     EvidencePanel, SourceBadge, FreshnessTag
│       │   ├── risk/                         RiskIndicator, WarningBanner
│       │   └── common/                       LanguageSwitcher, Loader, ErrorState
│       ├── lib/                              API client (generated from openapi.yaml), i18n
│       ├── locales/                          en.json, hi.json, mr.json
│       └── mocks/                            Mock API responses from contracts/sample_payloads
│
├── data/                              [A]
│   ├── raw/                                  Downloaded files (git-ignored)
│   ├── processed/                            Normalised NetCDF / GeoTIFF (git-ignored)
│   ├── geofences/                            Restricted zones & EEZ GeoJSON (committed)
│   └── fixtures/                             Small frozen datasets for demo & tests (committed)
│
├── scripts/
│   ├── seed_demo_data.py              [A]    Loads fixtures into PostGIS
│   ├── refresh_data.py                [A]    Manual connector run
│   └── run_scenarios.py               [A+B]  Executes scenario suite & prints pass/fail
│
├── evaluation/                        [A+B]
│   ├── scenarios.yaml                        Test queries + expected behaviour
│   └── results/                              Scenario run reports
│
└── docs/
    ├── plan/                          [A+B]  Project plan documents (this set of files)
    │   ├── 01_FILE_STRUCTURE.md
    │   ├── 02_DEVELOPER_A_RESPONSIBILITIES.md
    │   ├── 03_DEVELOPER_B_RESPONSIBILITIES.md
    │   ├── 04_COMMON_RESPONSIBILITIES.md
    │   └── 05_COMMON_REFERENCES.md
    ├── architecture.md                [A+B]
    ├── data_sources.md                [A]    Source, licence, update rate, known limits
    ├── agent_design.md                [B]
    ├── api_guide.md                   [B]
    ├── demo_script.md                 [A+B]
    └── references.md                  [A+B]  Final reference list for report
```

## Branching & collaboration rules

| Rule | Detail |
|---|---|
| Branches | `main` (always demo-able) ← `dev` ← `feat/a-*` and `feat/b-*` |
| Merge | Pull request into `dev`; the *other* developer reviews |
| Contracts | Changes to `contracts/` need both developers' approval |
| Mocks first | B builds against `contracts/sample_payloads` until A's real engines are ready; A tests engines standalone |
| Sync | 15-min daily check-in; 1 integration session every Friday |
| Freeze | `main` frozen from **Dec 27** – bug fixes only |
