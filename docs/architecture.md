# ORCA Architecture

**What this document is.** The single technical map of ORCA: how a question
travels from the browser to a grounded answer, which component owns each step,
which contracts hold the pieces together, and why the safety rules exist.
It is written for the jury and for the next developer; every claim below was
checked against the code on branch `mem_a` (28 Dec 2026, W4).

**Scope.** ORCA answers natural-language questions about marine conditions,
weather hazards, risk, Potential Fishing Zones (PFZ) and routes along the
Maharashtra-Goa coast (demo region: Mumbai to Goa). Part 1 covers the data
layer, official data intake, risk, quality gate, distance, geofences and a
Gate F route engine. Under Gate E Option A (28 Dec 2026) `compute_pfz` returns
an honest `insufficient_data` envelope pointing to the official INCOIS PFZ
advisories instead of inventing a suitability index. PostGIS is an optional
W6 extension only after code freeze and explicit user approval; it is not part
of the frozen Part 1 build.

---

## 1. Purpose and honesty principles

ORCA exists so a fisherman (or a jury) can see **where every number came from**
and can tell the difference between "checked, nothing found" and "not checked".
The non-negotiable rules that shape the architecture:

1. **Honesty over polish.** Missing data is `null` / `insufficient_data`; a gap
   is never filled with a guess, a default or an invented number.
2. **Official or primary data only.** Every threshold, zone and warning cites an
   official source (IMD, INCOIS, WMO, Copernicus, a gazette or ministry order).
   A number without a source is not allowed in code.
3. **Ask instead of assuming.** Missing location or time produces a question to
   the user, not a guessed place or time.
4. **Every action has a reason.** Code comments, commit messages and this
   document say *why*, not only *what*.
5. **IST everywhere.** Contracts, tool output and evidence use ISO-8601 with
   `+05:30`; providers publish UTC and the conversion happens once, at the data
   boundary.
6. **Contracts are law.** Tool outputs validate against
   `contracts/schemas/engine_io.schema.json`; changing a contract needs approval
   and tests in the same change.
7. **No secrets in the repo.** Only `.env.example` with empty values is
   committed; real credentials live in the developer's own `.env`.
8. **An empty list is not an all-clear.** Warnings and geofences only say "none"
   when the source was actually checked and is fresh.

---

## 2. System context

```
 User (browser, English / Hindi / Marathi)
   |
   |  POST /query            (JSON, optional ?stream=true for SSE)
   v
 Next.js frontend (B)                      frontend/src
   |
   v
 FastAPI app (B)                           backend/app/main.py
   |
   +--> intent_parser -> planner -> orchestrator
   |         (place/time)   (fixed table)   (parallel tools, 8 s timeout, 1 retry)
   |                                              |
   |                                              v
   |                                   A's tool facade (8 functions)
   |                                   backend/app/tools/__init__.py
   |                                              |
   |            +-------------------------------+-------------------------------+
   |            v                               v                               v
   |     connectors (read disk)            engines (pure)                 quality gate
   |     backend/app/connectors            backend/app/engines            backend/app/quality_gate
   |            |                               |                               |
   |            v                               v                               v
   |     data/processed (live cache)      rules YAML                     freshness / coverage /
   |     data/fixtures (frozen demo)      (thresholds)                   provenance / conflict
   |            ^
   |            |  scheduled prefetch (never inside a web request)
   |     scripts/refresh_data.py  ->  Copernicus Marine, Open-Meteo, NDMA SACHET
   |
   +--> response_assembler -> narrator (optional Groq, number guard) -> FinalResponse
```

External services are reached **only** by the refresh jobs, never by a user
request. Groq is optional: without a key the deterministic template answer is
used.

---

## 3. Component table

| Path | Owner | Responsibility |
|---|---|---|
| `frontend/src` | B | Chat UI, language switcher, map layers, evidence and warning panels. |
| `backend/app/main.py` | B | FastAPI app, CORS, router registration. |
| `backend/app/api` | B | HTTP layer: `/query` (JSON + SSE), `/health`, `/map/layers`, `/map/geofences`, `/evidence`. |
| `backend/app/supervisor/intent_parser.py` | B | Intent kind, place and IST time extraction (en/hi/mr); never guesses. |
| `backend/app/supervisor/planner.py` | B | Fixed intent -> agents/tools table. |
| `backend/app/supervisor/orchestrator.py` | B | Parallel tool calls, timeout/retry, failure caveats. |
| `backend/app/supervisor/response_assembler.py` | B | Warnings first, template answer from tool numbers, evidence + caveats. |
| `backend/app/supervisor/narrator.py` | B | Optional Groq rephrasing plus the number guard. |
| `backend/app/agents` | B | Five thin specialist agents over A's tools. |
| `backend/app/llm` | B | Groq client, tool registry (argument names are a contract), versioned prompts. |
| `backend/app/i18n` | B | English/Hindi/Marathi templates and optional speech adapter. |
| `backend/app/tools` | A | Public facade: `get_ocean_conditions`, `get_weather_hazards`, `compute_risk`, `compute_pfz`, `check_geofence`, `check_route_geofence`, `compute_route`, `run_quality_gate`. |
| `backend/app/connectors` | A | One file per source; Copernicus NetCDF, Open-Meteo grid, SACHET CAP warnings, GEBCO land/water grid. |
| `backend/app/processing` | A | UTC -> IST and unit normalisation, nearest ocean cell, NetCDF reading. |
| `backend/app/engines` | A | Deterministic, side-effect-free engines: geofence, risk, distance and route A* (`backend/app/engines/route_astar.py`); `backend/app/engines/pfz_engine.py` is a docstring only because Gate E Option A has no scoring method. |
| `backend/app/engines/rules` | A | YAML thresholds and warning precedence, each value with a source. |
| `backend/app/quality_gate` | A | Freshness, coverage, provenance and conflict checks over evidence. |
| `backend/app/catalog/source_registry.py` | A | One list of sources, datasets, licences and region bounds. |
| `backend/app/cache.py` | A | Optional Redis cache for tool results; a Redis outage never breaks a question. |
| `backend/app/config.py` | A+B | Settings: data mode, demo clock, snapping, freshness, warnings, Redis, Groq. |
| `contracts/schemas` | A+B | JSON schemas for the request, intent, evidence, engine I/O and final response. |
| `data/fixtures` | A | Frozen Copernicus/Open-Meteo/warning snapshot plus the official GEBCO_2026 land/water subset (`data/fixtures/gebco/`) for offline demos and tests. |
| `data/geofences` | A | Curated official zones, official source coordinates in `sources/`, build/verify rules. |
| `scripts/build_zones.py` | A | Build `data/geofences/zones.geojson` deterministically from `data/geofences/sources/` (`--check` compares). |
| `scripts/verify_zones.py` | A | Validate zones against official sources: shapes, ids, `verified:false` allowlist, region, radius, area. |
| `data/processed` | A | Runtime live cache written by the refresh jobs (git-ignored). |
| `data/raw` | A | Raw downloads and probes (git-ignored). |
| `scripts/refresh_data.py` | A | Prefetch Copernicus, Open-Meteo and warnings; atomic file replace. |
| `scripts/run_scenarios.py` | A+B | Run `evaluation/scenarios.yaml` against real tools and report pass/fail. |
| `evaluation/scenarios.yaml` | A+B | Shared regression cases (conditions, risk, warnings, geofence, PFZ, route, languages, traps); direct tool cases cover geofence checks the fixed chat intents do not expose yet. |
| `docker-compose.yml` | A+B | backend, redis, refresh-data, refresh-warnings, manual refresh, frontend. |
| `backend/tests` | A+B | Unit and integration tests (477 after W2; W4 adds scenario-runner tests, exact count in `docs/agent_progress.md`). |
| `docs` | A+B | Architecture, data sources, references, agent design, API guide, demo script, release checklist, task reports. |

---

## 4. Data flow of one question

Example: "Marine conditions near Mumbai tomorrow 6 AM".

1. **Browser -> API.** The frontend sends `POST /query` with `query` and
   `language`. With `?stream=true` the same work is streamed as SSE events
   (`agent_start`, `tool_start`, `tool_done`, `answer`).
2. **Intent.** `backend/app/supervisor/intent_parser.py` extracts the kind
   (`conditions`, `risk`, `pfz`, `route`), the place from a small gazetteer and
   the time as IST. If the place or time is missing, the response is
   `insufficient`: no tool is called and the user is asked for the missing field.
3. **Plan.** `backend/app/supervisor/planner.py` maps the intent to a fixed set
   of tools. The LLM does not choose tools on the demo path. Every intent plans
   `get_weather_hazards` so active official warnings are shown first (F1b,
   26 Dec 2026).
4. **Orchestrate.** `backend/app/supervisor/orchestrator.py` calls the planned
   tools in parallel with an 8 s timeout and one retry. A failure becomes a
   caveat; successful tools keep their data.
5. **Tool call.** `backend/app/llm/tool_registry.py` calls A's facade
   (`backend/app/tools/__init__.py`). Each tool reads local data, normalises it
   to IST and contract units, extracts the nearest valid ocean cell, attaches
   evidence and returns the standard envelope.
6. **Quality checks.** `backend/app/quality_gate` inspects the evidence:
   freshness, coverage, provenance and cross-source conflicts. Conflicts are
   **flagged, never silently resolved**. T4 engine, the `run_quality_gate` tool
   and the Gate B orchestrator wiring are implemented (W1, 27 Dec 2026): the
   orchestrator collects uniquely identified evidence from all tool results,
   calls `run_quality_gate` once per response and appends warn/fail details to
   `caveats`.
7. **Assemble.** `backend/app/supervisor/response_assembler.py` puts official
   warnings first, builds the template answer only from tool values, converts
   display units (for example wind in km/h and knots) and adds honest caveats
   for fixtures, stale/partial data and missing values.
8. **Narrate (optional).** `backend/app/supervisor/narrator.py` may ask Groq to
   rephrase the template. The number guard compares every number in the LLM text
   with the tool facts; an invented number rejects the LLM text and the template
   is used instead.
9. **Respond.** `FinalResponse` carries `answer`, `language`, `warnings`, `risk`,
   `map_layers`, `evidence` and `caveats`. The UI renders warnings above
   model-based output and shows a DEMO DATA badge for fixtures.

**Where numbers come from:** only tool results (`value` + `unit` +
`evidence_ids`). The LLM is never allowed to supply a number, a warning, a
threshold or a place. Display units are produced deterministically by the
assembler.

---

## 5. Contracts and statuses

The schemas in `contracts/schemas` are the agreement between A and B:

| File | What it fixes |
|---|---|
| `contracts/schemas/query_request.json` | `query` + `language` (`en`, `hi`, `mr`). |
| `contracts/schemas/intent.schema.json` | Parsed kind, place, time, missing fields. |
| `contracts/schemas/evidence.schema.json` | Source, `valid_at`, `fetched_at`, freshness, coverage, confidence, `is_fixture`, checksum. |
| `contracts/schemas/engine_io.schema.json` | Envelope plus `RiskOutput`, `PFZOutput`, `GeofenceOutput`, `RouteOutput`, `QualityGateOutput`. |
| `contracts/schemas/final_response.schema.json` | What the browser receives. |

Every tool returns the same envelope: `function`, `status`, `computed_at` (IST),
`inputs_used`, `evidence`, `reason`, `limitations`, plus function-specific
fields. Every measurement is `{value, unit, evidence_ids}` with a fixed unit set
(`m`, `s`, `deg`, `m/s`, `degC`, `mg/m3`, `mm/h`, `km`, `nm`, `score`,
`fraction`). A non-null value must reference real evidence.

| Status | Meaning | What the user sees |
|---|---|---|
| `ok` | Everything needed was available and fresh. | Normal answer. |
| `partial` | Something is missing or unconfirmed. | Answer plus a caveat naming the gap. |
| `insufficient_data` | Nothing usable was available. | "Not enough data", no invented numbers. |
| `error` | Invalid input or an internal failure. | Plain reason; other tools still shown. |

Evidence confidence is `low`, `medium` or `high`; model forecasts are never
`high`. Fixtures carry `is_fixture: true` and freshness `unknown` on purpose.
Changing any of this requires both developers, a version note and tests.

### Quality gate (T4, implemented 26 Dec 2026)

`run_quality_gate(evidence_list)` is a deterministic check over evidence objects
only; it never reads the clock or fetches data. Output `overall` is the worst
status of the four contract checks (`pass` < `warn` < `fail`). Tool `status` is
`ok` when checks ran (even if `overall` is `warn`/`fail`), `insufficient_data`
for an empty list (all four checks fail: an empty list is not an all-clear) and
`error` for invalid input. Invalid/missing `freshness.status`,
`coverage.status`, `confidence`, `is_fixture`, `variables`, `evidence_id` or
unknown fields are input errors. Missing `source`/`valid_at`/`fetched_at` are
**provenance** failures (`overall: fail`, offending ids named), not input
errors.

| Check (contract enum) | pass | warn | fail |
|---|---|---|---|
| `freshness` | all `fresh` or `unknown` (fixtures/static), demo-data note on fixtures | any `aging` or unrecognised status | any `stale` |
| `coverage` | all `full` | any `partial` (carries the snapping/gap note) or unrecognised status | any `none` |
| `conflict` | single source per numeric variable, or agreeing readings on the approved path | variable reported by several sources without numeric readings, or readings above tolerance | never |
| `uncertainty` | all `medium`/`high` | any `low` (quotes the evidence `reason`) or unrecognised confidence | provenance failure (folded here, see below) |

- **Provenance is folded into `uncertainty`.** `QualityCheck.check` only allows
  `freshness|coverage|conflict|uncertainty` (contract is law), so a provenance
  violation sets the `uncertainty` check to `fail` and keeps the offending ids
  and missing fields in `detail` / `evidence_ids`. Every evidence object must
  carry source `source_id`+`name`, and `valid_at`/`fetched_at` as IST `+05:30`
  timestamps; duplicate `evidence_id`s fail. `check_provenance` also validates
  local-measurement references (`evidence_ids` must exist and be valid; only
  non-null values need references) for engine-level callers.
- **Conflict tolerance is disabled by default.** No official or user-approved
  numeric tolerance exists for ORCA variables, so none is invented. Evidence
  objects carry no measured values/units, so the tool path can only report
  variable/source overlap ("nothing numeric to compare", status `warn`) when
  several sources claim the same numeric variable; `active_warnings` and
  `restricted_zones` are non-numeric and excluded. The pure engine
  `detect_conflicts(readings, tolerance)` compares same-variable/same-unit
  readings across **different** sources and flags any non-zero difference when
  `tolerance` is `None`; a future approved tolerance is a relative difference
  `|a-b| / max(|a|,|b|)`. Same-source readings, different units and single-source
  groups are never flagged as conflicts. Flagged entries use the contract shape
  `{variable, values, resolution: "flagged_not_resolved"}`; timing/`data_kind`/
  resolution differences are reported in the check `detail` because the
  contract has no fields for them.
- **Wiring (Gate B, implemented W1 27 Dec 2026).** The orchestrator collects
  unique evidence from all tool results (the same `evidence_id` reported by
  several tools is one piece of evidence; first occurrence kept), calls
  `run_quality_gate` once per response in `build_response` (so `/query` and SSE
  share it), and appends each returned `limitations` entry (the warn/fail check
  details) to `resp.caveats`. Malformed tool results are skipped; a failing gate
  call adds a safe caveat instead of breaking the response. The gate is never
  called for `insufficient` responses.

---

## 6. Data layer

**Prefetch, not pull-through.** `scripts/refresh_data.py` downloads the region
into `data/processed` on a schedule: Copernicus waves/currents/chlorophyll and
the Open-Meteo grid every 6 h, official SACHET warnings every 30 min. Tools read
from disk. If the live cache is absent, `DATA_MODE=auto` falls back to the frozen
`data/fixtures` and every evidence object says `is_fixture: true`.

**Why the web request never calls Copernicus.** A single Copernicus subset call
takes about 6 s and needs credentials and polite retry behaviour; doing that
inside a user request would make the demo slow and fragile. The prefetch keeps
the request path fast and makes an offline demo possible.

**Modes.** `DATA_MODE=auto` (cache if present, else fixtures), `live` (cache only,
never fixtures) and `fixtures` (offline demo only). The mode is a setting, not a
code path hidden in a connector.

**Demo clock (option C).** The frozen fixtures cover 6-9 Dec 2026. Setting
`DEMO_NOW_IST=2026-12-06T08:00:00+05:30` makes "today"/"tomorrow" count from that
moment, so the demo works on any real day without pretending the data is live.
Empty means the real clock.

**Atomic refresh.** Downloads go to a temporary file and replace the real file
only when complete; a failed download keeps the previous file. Warnings are
incremental (only unseen alert URLs are fetched) and alerts expired for more
than 7 days are dropped.

**Cache.** Redis is optional (`REDIS_URL`). The tool cache key includes the data
files' modification times, so a refresh invalidates old answers immediately. If
Redis is down, tools run normally and the cache is skipped for 60 s.

**Route data (W2, Gate F approved 28 Dec 2026).** `compute_route` reads the
static GEBCO_2026 15 arc-second subset in `data/fixtures/gebco/` (checked in
`data/processed/gebco/` first), the active geofence zones, Copernicus waves
and Open-Meteo wind resampled onto the GEBCO grid, and SACHET/curated official
warnings. GEBCO is used only as a land/water mask: elevation >= 0 m (including
exact 0 and non-finite) is blocked. The grid's own warning says it must not be
used for navigation or any purpose relating to safety at sea, and every route
also says "Not checked against vessel draft, reefs or official nautical
charts." There is no scheduled GEBCO refresh job; see `docs/data_sources.md`
and `docs/agent_reports/W2.md`.

**PFZ data (W3, Gate E Option A approved 28 Dec 2026).** `compute_pfz` never
invents a suitability score or cell. Valid requests return `status:
insufficient_data` with an empty FeatureCollection, a plain reason that no
official method applies to the available data, and the official INCOIS
advisory URL `https://incois.gov.in/MarineFisheries/PfzAdvisory`. Invalid
input returns `status: error`. Research is kept in `docs/agent_reports/W3.md`.

---

## 7. Quality and safety mechanisms

- **Number guard:** every number in LLM text must exist in the tool facts;
  otherwise the template answer is used.
- **Evidence for every number:** measurements reference evidence ids, and the UI
  shows source, IST timestamp, freshness, coverage and confidence.
- **Partial vs insufficient:** a missing variable becomes `null` and a caveat; it
  is never scored as zero or replaced by a default.
- **Official warnings first:** warnings are rendered above model output for
  conditions, risk, PFZ and route questions (F1b, 26 Dec 2026: every planner
  intent includes `get_weather_hazards`). An active official warning can raise
  risk but never be lowered by a model (implemented with the precedence rules in
  T3).
- **Warning precedence fails closed:** missing/empty `warning_precedence` rules
  raise inside the engine and become a tool `status: error`; malformed or
  unknown-severity warnings are disclosed in `limitations` instead of silently
  dropped (F1a, 26 Dec 2026).
- **Fixture honesty:** `is_fixture: true` produces the DEMO DATA badge and a
  caveat.
- **Freshness:** cache younger than 12 h is `fresh`, up to 36 h is `aging`,
  older is `stale`. Warnings use 3 h / 12 h plus a 7-day "feed alive" rule.
- **Snapping:** a land or NaN point snaps to the nearest ocean cell within
  max(15 km, 1.5 x the dataset cell size); Open-Meteo allows 30 km. The cell
  actually used is reported. Farther away means `insufficient_data`.
- **Geofences:** an empty zone file returns `insufficient_data` with the explicit
  note that this is **not** an all-clear. A point on an edge counts as inside
  (the safe side). An approximate/derived boundary is flagged `verified: false`
  and the limitation is shown. `data/geofences/zones.geojson` currently has 128 zones: the
  approximate Malvan box (`verified:false`), 3 verified Goa 2022 no-fishing
  polygons, and 124 derived 500 m geodesic circles (`verified:false`) around
  the in-region WGS-84 offshore platform points of S.O. 2565(E) 2025 Table A
  (Gate D decisions; see `data/geofences/README.md`).
- **Route policy (Gate F, W2):** 8-connected deterministic A* with straight-line
  great-circle km heuristic (admissible because every edge costs at least its
  distance). PROPOSED cost = `distance_km` base + `distance_km * wave_points/100`
  wave penalty + wind points into `hazard_penalty` the same way; `current_penalty`
  is 0 because no official current threshold was adopted. Points come only from
  `backend/app/engines/rules/risk_thresholds.yaml`. Missing wave/wind values are
  never guessed or penalised and set `status: partial` with disclosure. Active
  land/zone checks include the exact endpoints, conservative buffered zones and
  a final re-check of every returned segment against GEBCO land rectangles and
  original zone geometries. Start/end on land or in an active zone, or an
  unreachable route, returns `insufficient_data` with no path. **C1 (approved
  29 Dec 2026):** a start/end point on land is moved to the nearest GEBCO sea
  cell outside every loaded zone within 15 km; original point, moved point and
  distance are disclosed in `reason` and `limitations` with the label "not an
  official harbour or departure point", and no sea cell within 15 km still
  returns `insufficient_data`. Severe wave/wind path cells or an active official
  warning for the area are stated first in `reason` and `limitations`.
- **PFZ policy (Gate E Option A, W3):** no scoring engine; valid requests return
  `insufficient_data`, no cells, low confidence and the official INCOIS link.
  An empty PFZ layer is explicitly not a statement that there are no fish.
- **Determinism:** engines are pure functions; no randomness and no clock inside
  an engine. Time is passed in.

---

## 8. Deployment

`docker-compose.yml` runs:

| Service | Purpose | Port / schedule |
|---|---|---|
| `backend` | FastAPI API (uvicorn) | container 8000, host `BACKEND_PORT` (8010 in `.env.example`) |
| `redis` | Optional tool cache | internal 6379 |
| `refresh-data` | Copernicus + Open-Meteo prefetch | every `REFRESH_DATA_SECONDS` (21600 = 6 h) |
| `refresh-warnings` | SACHET warning prefetch | every `REFRESH_WARNINGS_SECONDS` (1800 = 30 min) |
| `refresh` | Manual one-off refresh (`--profile tools`) | on demand |
| `frontend` | Next.js UI | host 3000 |

Volumes: `./data:/app/data`, so fixtures, the live cache and geofence zones stay
on the developer's disk. The image is pinned to Python 3.12 because the
scientific packages ship ready wheels for it.

Environment variables: `BACKEND_PORT`, `DATA_MODE`, `USE_MOCKS`, `DEMO_NOW_IST`,
`REFRESH_DATA_SECONDS`, `REFRESH_WARNINGS_SECONDS`, `REDIS_URL` (compose sets it),
`GROQ_API_KEY` (optional), `COPERNICUSMARINE_SERVICE_USERNAME` /
`COPERNICUSMARINE_SERVICE_PASSWORD` (only in `.env`), `FRONTEND_ORIGIN`,
`NEXT_PUBLIC_API_URL`.

**Healthcheck.** `backend/Dockerfile` probes `/health`; `docker compose ps`
reports `healthy` only when the API answers. The refresh jobs do not run uvicorn,
so `docker-compose.yml` disables the inherited healthcheck for them.

---

## 9. Decision log

| Date | Decision | Why | Alternatives rejected |
|---|---|---|---|
| 5 Dec 2026 | IST-only in contracts (`+05:30`) | One timezone avoids mixed timestamps in evidence and UI. | Per-source local times, naive timestamps. |
| 6 Dec 2026 | Demo clock (option C), `DEMO_NOW_IST` | Frozen fixtures must answer "tomorrow" on any demo day without faking live data. | Re-snapshot every morning; pretending fixtures are live. |
| 5 Dec 2026 | Open-Meteo for wind/rain/visibility | Free, hourly, covers the region; licence is CC BY 4.0 non-commercial. | Paid providers; scraping IMD pages. |
| 7 Dec 2026 | SACHET CAP feed for official warnings | One feed republishes IMD, INCOIS and state alerts; IMD's own CAP feed was empty. | IMD CAP feed; hand-copied warnings. |
| 7 Dec 2026 | SACHET matching by region text | CAP polygons are not reliable across senders; over-inclusion is the safe side. | Polygon-only matching (would hide broad Arabian Sea alerts). |
| 7 Dec 2026 | Malvan sanctuary box marked `verified: false` | The 1987 gazette coordinates do not reproduce the stated area; no official boundary file yet. | Digitising by eye; silently using a wrong polygon. |
| 20 Dec 2026 | Redis is optional | Speeds up repeated demo questions without making an outage fatal. | Mandatory cache; no cache at all. |
| 20 Dec 2026 | Host port 8010 | Another local project holds host port 8000; compose supports `BACKEND_PORT`. | Stopping the other project; hard-coding 8000. |
| 21 Dec 2026 | Gate A approved risk policy: wave >4.0 m severe, swell >4.0 m high, wind 4-class at 17/28/34 kt, max-of-points score, warnings raise never lower, no factor → nulls/`insufficient_data` | Official classes alone did not map to ORCA levels; the user approved the safety-first policy for small fishing boats. | Averaging factors (dilutes a severe hazard); letting warnings lower a model level; scoring missing factors as 0. |
| 21 Dec 2026 | `risk_engine.compute` is pure; `backend/app/tools/risk.py` wraps it and calls the two facade tools | Keeps thresholds reproducible and testable without I/O while reusing the same cache/evidence/warning filtering as conditions. | Hitting connectors directly from the risk tool (duplicate caching and evidence logic). |
| 21 Dec 2026 | Wind YAML key `wind_speed_kt`, converted from `wind_speed_ms` by 3600/1852 with a 1e-6 kt comparison tolerance at inclusive bounds | IMD classes are in knots while the contract stores m/s; the tolerance only absorbs float/6-decimal boundary notation and nothing is rounded in output. | Storing wind thresholds in rounded m/s (shifts official boundaries). |
| 21 Dec 2026 | Warning tie-break: highest forced level, then latest `valid_from`, then `warning_id` | Deterministic when several active warnings arrive. | Input list order (depends on feed order). |
| 21 Dec 2026 | Partial inputs never upgraded to `ok`; warning override left `applied:false` with null ids when it does not raise | Honesty: a risk answer must expose missing/partial inputs, and the override record only names a warning that actually changed the level. | Reporting `ok` when both data and warnings were present but one input was partial. |
| 26 Dec 2026 | F1a: missing/empty `warning_precedence` raises (tool `status: error`); malformed/unknown-severity warnings become limitations | A safety override must fail closed and no supplied warning may be silently dropped. | Treating missing precedence as "no override"; skipping bad warnings silently. |
| 26 Dec 2026 | F1b: every planner intent includes `get_weather_hazards`; risk/pfz/route responses now carry top-level warnings and evidence | An official warning must appear first even when the question only asks for risk, PFZ or route; approved by the user on 26 Dec 2026. | Leaving warnings nested only in tool output; assembler-only extraction (pfz/route had no warning source). |
| 26 Dec 2026 | T6: IMD fishermen bulletin is a hand-curated fixture (`data/fixtures/warnings/curated.json`, `source_id: "imd"`), current RSMC New Delhi PDF used after the Mausam Mumbai endpoint returned a stale 9 Sep 2026 PDF | The bulletin is a PDF without a stable machine format; manual curation with source URL, retrieval time and reviewer keeps every number traceable, and `is_fixture: true` + confidence `medium` make it honest. | Scraping the stale Mausam PDF; OCR/parser automation for one demo window; hiding SACHET results when curated exists. |
| 26 Dec 2026 | T6: curated high-sea warning mapped to CAP Moderate -> `watch` (context only); coastal/high-wave `Nil` produces no alert; text matching unchanged | The bulletin has no CAP severity; its only warning was beyond 75 km and its coastal belts were Nil, so it must not raise the model level. | Dropping the high-sea context warning; treating every bulletin line as Severe. |
| 26 Dec 2026 | T4: quality gate lives in `backend/app/quality_gate/` + `backend/app/tools/quality.py`; four contract checks; overall = worst present status; fixtures pass freshness with a demo-data note; coverage `partial` keeps its snapping note | T4 spec and contract enum; a zero-count status must not outrank a present one, and fixtures are honest official snapshots, not stale live data. | Calling a stale or empty list a pass; adding a `provenance` value to `QualityCheck.check` without a contract change. |
| 26 Dec 2026 | T4: provenance violations are reported through the `uncertainty` check (`fail`) with offending ids; provenance validates source/IST timestamps/duplicate ids and optional measurement links | Contract enum has no `provenance` value; folding keeps output contract-valid while still failing the answer. | Silently dropping provenance failures; editing the schema without approval. |
| 26 Dec 2026 | T4: no invented conflict tolerance; evidence-only path says "nothing to compare" unless a numeric variable is claimed by >= 2 sources; `detect_conflicts` tolerance defaults to `None` (disabled, any non-zero difference flagged) with relative-difference option for an approved tolerance; context differences go in `detail` | No official/user-approved tolerance exists for ORCA variables; the teampfl 0.3 C/1.0 C examples are illustrative. Cross-source disagreement must be flagged, never auto-resolved. | Hard-coding 0.3/1.0 C; picking a "winner" source; reporting "no conflict" when nothing numeric was compared. |
| 27 Dec 2026 | W1/Gate B: orchestrator collects unique evidence (first occurrence per `evidence_id`), calls `run_quality_gate` once in `build_response` (not for `insufficient`), appends gate limitations to caveats, and fails safe if the gate call errors | Approved Gate B decision; one gate call covers `/query` and SSE, and the quality result must be visible to the user without being able to break an answer. | Calling the gate per tool; silently dropping gate warnings; skipping the gate on tool errors. |
| 27 Dec 2026 | W1/Gate D: `data/geofences/zones.geojson` is built by `scripts/build_zones.py` from official coordinates in `data/geofences/sources/` and verified by `scripts/verify_zones.py`; add the 3 Goa 2022 no-fishing polygons (`restricted`, `verified:true`) | Gate D1 approval; official order prints exact vertices and the zone is permanent with no season. | Digitizing by eye; adding a season not stated in the order. |
| 27 Dec 2026 | W1/Gate D2 (Option B): add 124 derived 500 m geodesic circles (`verified:false`, `restricted`) around the in-region WGS-84 Table A points of S.O. 2565(E) 2025; `applies_to` discloses derivation, para 3 exceptions and incomplete list; Malvan stays approximate; no PLA rectangle, no monsoon zone without official geometry | Gate D2 approval; the gazette gives coordinates plus a 500 m legal designated distance, not polygons, and the 2009 Everest-1830 table is unusable, so the list is incomplete. | Leaving platforms out entirely; inventing official polygons or para 3 exemptions; digitizing port or monsoon boundaries without geometry. |
| 28 Dec 2026 | W3/Gate E Option A: no PFZ scoring engine; return contract-valid `insufficient_data` with empty cells, plain reason and official INCOIS advisory URL | INCOIS publishes no official numeric suitability method for ORCA's coarse model SST/chlorophyll inputs; inventing an index would break the official-data-only rule. | Inventing a 0..1 index or thresholds from research papers; silently returning an empty layer that could be read as "no fish". |
| 28 Dec 2026 | W2/Gate F: block GEBCO elevation >= 0 m, no invented draft/depth; PROPOSED cost from approved risk YAML only with `current_penalty = 0`; missing wave/wind = no penalty + `partial`; active zones excluded; 8-connected A* with straight-line km heuristic; exact start/end and final segment re-checks; severe cells or active official warnings first in `reason`/`limitations` | Approved Gate F policy: a penalty alone must never make a dangerous route look safe, and the land mask must be official. | Letting a low cost hide severe cells or warnings; guessing a safe depth or draft; inventing a current threshold; smoothing over land/zones without re-checking. |
| Post-freeze (W6, optional) | PostGIS may be considered for audit/alert history/zones only after freeze and explicit user approval | Spatial history and zone queries could use a database later. | Adding a database in the frozen Part 1 build or without approval (scope and schedule risk). |

---

## 10. Known limitations

- **Fixtures are frozen** for 6-9 Dec 2026; outside that window a live refresh is
  required, or the demo clock must be set inside it.
- **Risk is a proposed model, not an official risk product.** The engine is
  implemented and tested (T3B, 21 Dec 2026), but the point values, max-of-points
  score and level mapping are user-approved ORCA policy built on WMO/IMD
  classes; every output carries `"Proposed risk model - requires validation"`
  and `docs/risk_model.md` records the sources and approved decisions. Wave
  period, gusts, visibility, rain rate and current speed are not scored.
- **Quality-gate wiring is implemented.** Since W1 (27 Dec 2026) the
  orchestrator calls the real `run_quality_gate` once per response and appends
  warn/fail check details (for example low-confidence evidence) to caveats.
  The engine and tool have been in place since T4 (26 Dec 2026).
- **Quality-gate limits.** Evidence objects carry no numeric values or units,
  so the chat tool can only flag cross-source numeric-variable overlap, not
  actual numeric disagreement; numeric conflict resolution uses
  `detect_conflicts` once approved readings are supplied. Provenance failure
  appears under the `uncertainty` check because the contract enum has no
  `provenance` value. Conflict tolerance is disabled by default because no
  official/user-approved tolerance exists. Research features not in the
  evidence contract (separate observation/forecast/retrieval ages, quality
  states, derived-product input lineage) are mapped in
  `docs/plan/06_TEAMPFL_RESEARCH_ALIGNMENT.md`; they need contract changes and
  are not silently approximated.
- **Top-level warnings come from `get_weather_hazards`.** Since F1b
  (26 Dec 2026) the planner includes it for risk, PFZ and route too, so active
  official warnings appear first. Tool results embedded in `risk`/`pfz`/`route`
  are still passed through unchanged. Since C2 (29 Dec 2026) the assembler also
  adds route/PFZ `reason` and all tool `limitations` verbatim to the visible
  chat `caveats` list; official warnings remain the separate first block and
  are not reordered.
- **PFZ is an honest "not available", not a map of fish.** Since W3 (28 Dec
  2026) `compute_pfz` returns `status: insufficient_data`, an empty cell set and
  the official INCOIS PFZ advisory URL under Gate E Option A. No official
  numeric method applies to ORCA's coarse model inputs; no index is invented.
- **Routing is a PROPOSED route-cost model and a land/zone avoidance tool, not
  a navigation product.** The W2 A* runs on the GEBCO_2026 15 arc-second
  (about 460 m) subset with no smoothing. The land mask can miss narrow
  coastal features; GEBCO explicitly warns against navigation use, and every
  route says it is not checked against vessel draft, reefs or official nautical
  charts. City gazetteer coordinates such as Mumbai and Ratnagiri are on land in
  GEBCO; since C1 (29 Dec 2026) route endpoints there move at most 15 km to the
  nearest GEBCO sea cell outside every loaded zone and disclose the original
  point, moved point, distance and "not an official harbour or departure point"
  (no sea cell within 15 km still returns `insufficient_data`). Wave/wind penalties
  use the PROPOSED risk bands and nearest valid grid values (missing data makes
  the route `partial`); route warnings are matched by place-name text at the
  start point only, not by mapped warning polygons. The edge hazard convention is
  the conservative maximum of the two endpoint cell points (open ask to confirm
  the edge convention). See `docs/agent_reports/W2.md`.
- **PostGIS is not in Part 1.** It is the optional W6 candidate only after code
  freeze and explicit user approval; the frozen build uses JSON files and in-memory
  state.
- **IMD fishermen bulletin is a frozen, manually curated copy.** `data/fixtures/warnings/curated.json`
  holds the 25 Dec 2026 RSMC New Delhi bulletin (valid 25-29 Dec 2026) because the Mausam Mumbai
  endpoint still served the 9 Sep 2026 PDF on 26 Dec 2026. It is `is_fixture: true` with confidence
  `medium` and needs re-curation for any later period; it is not an automated ingest.
- **SACHET reuse terms are unconfirmed.** The NDMA website policy has an empty copyright section and
  permits linking, not explicitly copying alert text; ORCA links every alert to its SACHET URL and
  the open question was sent to the user on 26 Dec 2026.
- **Geofences cover only what has official coordinates.** `data/geofences/zones.geojson`
  contains the approximate Malvan box, 3 verified Goa 2022 no-fishing polygons,
  and 124 **derived** 500 m platform circles (`verified:false`) whose list may
  be incomplete (the 2009 original table is unusable) and whose para 3
  exceptions are not modelled. Monsoon bans, the 12 nm/EEZ line, Mumbai port
  limits, naval exercise areas and TSS have no official geometry in hand and are
  omitted; the official Malvan boundary is still missing. An unmatched result is
  reported as "no listed zone contains this point", never "safe". See
  `data/geofences/README.md` and `docs/agent_reports/W1.md`.
- **Warnings are text-matched**, so a broad "Arabian Sea" alert can appear for a
  point it does not strictly cover. That is deliberate over-inclusion.
- **Chlorophyll is coarse** (about 28 km, daily) and SST is a model value at
  0.49 m, not satellite skin temperature.
- **Open-Meteo is non-commercial** and must be credited in the UI.
- **Offline map fallback.** Since C3 (29 Dec 2026)
  `frontend/src/components/map/MapView.tsx` keeps the remote MapLibre demo
  style when online, but if its style fails to load or does not load within
  4 s it switches to a plain local background style with no sources or
  third-party data. Markers and the route/PFZ/geofence overlay cards remain
  visible, and the map pane stays viewport-height (`h-screen`, sticky on
  desktop) so overlays remain on screen while chat scrolls. The fallback is a
  flat background, not coastlines or tiles.
- **The LLM narrator is optional.** Without Groq the template answer is used; the
  number guard protects both paths.
- **No alert history or audit database** until Part 2.

---

## 11. How to run, test, refresh and freeze

### Run with Docker (recommended)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

- UI: `http://localhost:3000`
- API docs: `http://localhost:8010/docs`
- Health: `http://localhost:8010/health` -> `{"status":"ok",...}`
- Smoke query:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8010/query `
  -ContentType "application/json" `
  -Body '{"query":"Marine conditions near Mumbai tomorrow 6 AM","language":"en"}'
```

### Run locally (Python 3.12)

```powershell
.venv\Scripts\Activate.ps1
cd backend
python -m uvicorn app.main:app --reload
```

### Tests and scenarios

```powershell
cd backend
python -m pytest -q
cd ..
python scripts/run_scenarios.py
python scripts/check_docs_paths.py
```

`scripts/check_docs_paths.py` fails if a backticked repo path in this document
does not exist, so the architecture cannot drift away from the tree.

### Refresh data

```powershell
docker compose --profile tools run --rm refresh
```

or, with Copernicus credentials in the environment:

```powershell
python scripts/refresh_data.py --target processed --days 4
python scripts/refresh_data.py --only warnings
```

### Freeze (27 Dec 2026)

1. Refresh once more and take a new snapshot:
   `python scripts/refresh_data.py --target fixtures --days 4`.
2. Commit the new files under `data/fixtures` and set `DEMO_NOW_IST` inside the
   snapshot window.
3. Run the full gate (G1-G12), the scenario suite and a clean-clone test.
4. Tag the freeze commit; after that only bug fixes with tests are allowed.
