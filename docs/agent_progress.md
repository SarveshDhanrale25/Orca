# ORCA Part 1 — Agent Progress

Developer A (`mem_a`). Updated after every task. Statuses mirror the Part 1B
prompt §S1.3; gates and approved decisions are recorded here and in
`docs/architecture.md` §9.

## Progress table

| Task | Status | Evidence (tests / date) | Open gates |
|---|---|---|---|
| T1 housekeeping + Docker | DONE | 113 tests, Docker healthy 8010 (21 Dec 2026) | – |
| T2 architecture.md | DONE | 115 tests (21 Dec 2026) | – |
| T3A risk research | DONE | `docs/risk_model.md` draft (20 Dec 2026) | Gate A answered |
| T3B risk engine | DONE | 185 tests, scenarios 13/13 (21 Dec 2026); `docs/agent_reports/T3B.md` | – |
| F1 safety fixes | DONE | 197 tests, scenarios 13/13 (26 Dec 2026); `docs/agent_reports/F1.md` | – |
| T6 bulletin | DONE | 211 tests, scenarios 13/13 (26 Dec 2026); `docs/agent_reports/T6.md` | SACHET reuse terms ask (non-blocking) |
| T4 quality gate | DONE | Gate B wiring applied 27 Dec 2026; 392 tests, scenarios 13/13; `docs/agent_reports/T4.md`, `docs/agent_reports/W1.md` | Gate B resolved |
| T5 distance engine | DONE | 356 tests, scenarios 13/13 (26 Dec 2026); `docs/agent_reports/T5.md` | - |
| T7 official geofence data | DONE | Gate D approved 26 Dec 2026; implemented in W1 27 Dec 2026: 128 zones (1 approximate Malvan + 3 official Goa + 124 derived platform 500 m circles) built from `data/geofences/sources/`; `scripts/build_zones.py --check` and `scripts/verify_zones.py` pass; 392 tests, scenarios 13/13; `docs/agent_reports/T7.md`, `docs/agent_reports/W1.md` | Official Malvan boundary still missing (non-blocking, stays `verified:false`) |
| W1 Gate B + Gate D | DONE | 27 Dec 2026: 392 tests, scenarios 13/13, compose build backend exit 0, docs checks clean; `docs/agent_reports/W1.md` | W2/W3 input gates below |
| W2 route engine | DONE | 28 Dec 2026 Gate F implemented: pure A* in `backend/app/engines/route_astar.py`, GEBCO_2026 fixture 15 arc-sec subset + metadata in `data/fixtures/gebco/`, 64 new tests (477 total), scenarios 13/13; `docs/agent_reports/W2.md` | City gazetteer points are land (see W2 report); B-side visible reason/limitations diff awaiting approval |
| W2 `compute_route` tool | DONE | 28 Dec 2026 real tool in `backend/app/tools/route.py`; old stub removed; real Mumbai-Ratnagiri-Goa offshore routes under 3 s with 0 land/zone crossings; `docs/agent_reports/W2.md` | same |
| W3 PFZ "not available" + `compute_pfz` | DONE | 28 Dec 2026 Option A implemented: `backend/app/tools/pfz.py`, 22 tests in `backend/tests/unit/tools/test_pfz_tool.py`, contract + chat tests green, scenarios 13/13; `docs/agent_reports/W3.md` | B-side visible reason/URL diff proposed, awaiting approval |
| W4 scenarios + docs | DONE | 28 Dec 2026: 481 tests (+4 runner tests), scenarios 18/18 (+5 cases), docs/references.md filled, architecture/data_sources/geofence README updated, docs checks exit 0; `docs/agent_reports/W4.md` | User's five uncommitted files untouched, proposed diffs in W4 report |
| W5 freeze/demo prep | DONE (28 Dec dry run; 11 Jan refresh pending user) | 28 Dec 2026: clean clone 481 tests/18 scenarios, compose down -v/up --build healthy 8010, real conditions/risk/route/PFZ queries, frontend tsc/next build, UI/browser + live-clock warning banner checks, internet-off and Redis-off drills passed; `docs/RELEASE_CHECKLIST.md` written | 11 Jan 2027 user refresh with own Copernicus credentials; update date-dependent test/scenario constants and rerun gate after refresh (checklist 4.3) |
| C4 one fixture clock | DONE | 29 Dec 2026: `evaluation/fixture_clock.yaml` + `backend/app/fixture_clock.py` drive test/scenario clocks; 486 tests (+5), scenarios 18/18, compileall/pyflakes/docs/secrets/compose config+build green; `docs/agent_reports/C4.md` | 11 Jan refresh edits one manifest setting, then real refreshed expectations only |
| C1 route endpoint snap | DONE | 29 Dec 2026: land start/end moves to nearest GEBCO sea cell outside every zone within 15 km with full disclosure; 493 tests (+7), scenarios 18/18, real Mumbai->Goa and Mumbai->Ratnagiri chat routes `ok`, zero land/zone crossings, warm < 3 s; `docs/agent_reports/C1.md` | C2/C3/C5 follow-ups below |
| C2 visible route/PFZ reason | DONE | 29 Dec 2026: smallest assembler helper adds exact route/PFZ `reason` + all tool `limitations` to chat caveats; warnings remain first; 496 tests (+3), scenarios 18/18, real route 15 caveats / PFZ 9 caveats; `docs/agent_reports/C2.md` | C3/C5 follow-ups below |
| C3 offline map fallback | DONE | 29 Dec 2026: `frontend/src/components/map/MapView.tsx` falls back to a plain local background style (no sources/third-party data) on remote style error or 4 s timeout; marker + route/PFZ/geofence overlays visible with network blocked; `tsc`/`next build` exit 0; `docs/agent_reports/C3.md` | C5 follow-up below |
| C5 full gate + release hand-off | DONE | 29 Dec 2026: rebuilt Docker stack from `down -v`; 4 real `/query` paths (route `ok` 453.0 km with C1 snap + C2 caveats, PFZ honest `insufficient_data`), online + network-blocked UI checks, internet-off and Redis-off drills, local and clean-clone full gates; `docs/RELEASE_CHECKLIST.md` updated (masked creds, C4 manifest, offline map); `docs/agent_reports/C5.md` | PR review by user; 11 Jan 2027 user fixture refresh via second PR |
| W6 PostGIS | DEFERRED | Cut from Part 1 to protect the frozen build; requires explicit user approval after freeze | Not part of Part 1 submission |
| T8 closing PR | READY FOR REVIEW | PR text + compare link in `docs/RELEASE_CHECKLIST.md` section 5 and C5 report; Developer A does not open/merge PR or push `main` | User review, PR creation/merge on GitHub |

## Approved decisions (Gate A, 21 Dec 2026)

- Wave height: ≤1.25 m low/0; >1.25–2.5 moderate/25; >2.5–4.0 high/50;
  >4.0 severe/75 (upper bound belongs to the lower band).
- Swell height: ≤2.0 m low/0; >2.0–4.0 moderate/25; >4.0 high/50.
- Wind: 1 kt = 1852/3600 m/s exactly; <17 kt low/0, 17–<28 moderate/25,
  28–<34 high/50, ≥34 severe/75 (lower bound inclusive).
- Score = max(points of present scored factors); levels 0–24 low, 25–49
  moderate, 50–74 high, 75–100 severe; label
  `"Proposed risk model - requires validation"`.
- Precedence: `severe_warning` → at least severe/75; `warning` → at least
  high/50; `watch`/`advisory` no forced level; warnings only raise.
- No usable scored factor → `risk_level=null`, `risk_score=null`,
  `status=insufficient_data`, even if a warning exists.
- Unscored and disclosed in `limitations`: `wave_period_s`, `wind_gust_ms`,
  `visibility_km`, `rain_rate_mm_h`, `current_speed_ms`.
- A7 INCOIS director presentation marked **secondary**; live INCOIS page
  exposes alerts, not the threshold table. A8 IMD 14 Nov 2026 press release
  stays unused (0 KB / HTTP 404).

## New approvals (26 Dec 2026, "ALL REMAINING WORK")

- **Gate C:** user directed the agent to search/browse and download the latest
  official IMD fishermen PDF itself, recording source URL, issue/validity and
  retrieval date; no fabrication or stale cached copy.
- **Gate B:** approved as recommended — `backend/app/supervisor/orchestrator.py` calls
  `run_quality_gate` after the planned tools and appends `warn`/`fail` details
  to caveats; also surface `compute_risk` warnings/evidence on risk-only
  questions (delivered via F1b in `backend/app/supervisor/planner.py`). Exact T4 orchestrator diff
  must be shown before editing.
- **Gate D:** use only official and verified sources for geofences; present the
  candidate table before adding zones; find the official Malvan boundary.
- **F1:** implemented and green 26 Dec 2026 (`docs/agent_reports/F1.md`):
  warning precedence fails closed; malformed/unknown-severity warnings become
  limitations; `get_weather_hazards` is planned for risk/pfz/route so official
  warnings appear first.
- **F1b user approval:** exact planner diff recorded in the F1 report (only
  `get_weather_hazards` added to risk/pfz/route; no assembler change needed).

## Open gates

- **Gate B (T4):** RESOLVED 26 Dec 2026; exact diff applied 27 Dec 2026 in W1
  (`backend/app/supervisor/orchestrator.py`, tests in
  `backend/tests/unit/supervisor/test_orchestrator_quality_gate.py`). Real
  fixture response shows the low-confidence caveat
  `uncertainty (warn): Low confidence in 2 of 5 evidence item(s): ...` (see W1 report).
- **Gate C (T6):** RESOLVED for data (26 Dec 2026) - agent checked
  `mausam.imd.gov.in/mumbai/mcdata/fisherman.pdf` first (HTTP 200, but stale
  9 Sep 2026 PDF) and curated the current official RSMC New Delhi PDF (25 Dec
  2026 2100 IST, valid 25-29 Dec 2026) into
  `data/fixtures/warnings/curated.json` with full provenance; details in
  `docs/agent_reports/T6.md`. Remaining non-blocking ask: NDMA SACHET policy
  page has an empty copyright section and no explicit reuse licence, so the
  user was asked whether public-feed use with source links is acceptable for
  the demo or written permission is required.
- **Gate D (T7):** RESOLVED 26 Dec 2026 (D1 add 3 Goa 2022 polygons; D2 Option B
  124 derived 500 m geodesic circles `verified:false`; D4 no PLA rectangle; D5
  no monsoon zone without official geometry; Malvan box stays `verified:false`).
  Implemented 27 Dec 2026 in W1: `data/geofences/sources/`,
  `scripts/build_zones.py`, `scripts/verify_zones.py`, 128 zones in
  `data/geofences/zones.geojson`, tests in
  `backend/tests/unit/engines/test_official_zones.py`. Official Malvan boundary
  still missing (asked again; non-blocking for demo).
- **Gate E (W3 PFZ):** RESOLVED 28 Dec 2026 by user Option A - no invented
  index; `compute_pfz` returns contract-valid `status: insufficient_data` with
  plain reason and official INCOIS PFZ URL; implemented and tested 28 Dec 2026
  (`backend/app/tools/pfz.py`, `backend/tests/unit/tools/test_pfz_tool.py`,
  details in `docs/agent_reports/W3.md`). B-side visible reason/URL display
  was approved as C2 and implemented 29 Dec 2026 in
  `backend/app/supervisor/response_assembler.py` (see
  `docs/agent_reports/C2.md`).
- **Gate F (W2 route):** APPROVED 28 Dec 2026 and IMPLEMENTED 28 Dec 2026
  (`docs/agent_reports/W2.md`): block land where GEBCO elevation >= 0 m, no
  invented safe depth/draft, every route says "Not checked against vessel
  draft, reefs or official nautical charts."; PROPOSED cost = base
  distance_km, wave_penalty = distance_km * wave_points/100, wind points into
  hazard_penalty the same way, current_penalty = 0, points only from approved
  risk YAML; missing wave/wind = no penalty + `partial` + disclosed; land and
  active zones excluded; start/end blocked = `insufficient_data`. GEBCO_2026
  15 arc-sec subset (N 19.5, S 14.5, W 70.5, E 74.5) fetched from CEDA/GEBCO
  THREDDS on 28 Dec 2026 with DOI, sha256, attribution and navigation warning
  recorded in `data/fixtures/gebco/GEBCO_2026_n19.5_s14.5_w70.5_e74.5.metadata.json`.
  City gazetteer points (Mumbai, Ratnagiri) were land in GEBCO; C1 (approved
  29 Dec 2026) resolved this by snapping land endpoints up to 15 km with full
  disclosure. Open non-blocking ask remains: confirm the edge hazard convention
  (conservative max of endpoint points used).
- **W4 follow-ups (non-blocking):** PFZ/route `reason`/limitations visibility
  in chat was approved as C2 and implemented 29 Dec 2026 (see
  `docs/agent_reports/C2.md`). B-side visible chat display for the
  `check_geofence` result remains an open proposed B-side change. Exact proposed
  diffs for the user's five uncommitted files (`.env.example`, `README.md`,
  `docker-compose.yml`, `docs/api_guide.md`, `docs/demo_script.md`) are in
  `docs/agent_reports/W4.md`; those files were not overwritten by A.
- **W5/C5 follow-up (user-run):** demo window 12-13 Jan 2027. Run
  `scripts/refresh_data.py --target fixtures --start 2027-01-11 --days 4`
  with Copernicus credentials read masked in your own shell on 11 Jan, verify
  fixture coverage, update the single clock manifest
  `evaluation/fixture_clock.yaml` (`fixture_start_utc`,
  `snapshot_fetched_at_ist`, `snapshot_alert_count`) from the real refreshed
  data, re-check refreshed expectations listed in
  `docs/RELEASE_CHECKLIST.md` section 4.3, rerun the full gate, and rehearse
  live + offline backup modes. Cache-precedence pitfall: `DATA_MODE=auto`
  prefers existing `data/processed` even outside its date range; use
  `DATA_MODE=fixtures` or clear processed cache for fixture-clock runs. On
  28 Dec the 6 Dec demo clock had 0 active warnings (banner verified
  separately at live clock with the curated bulletin); since C3 (29 Dec 2026)
  the remote MapLibre style falls back to a plain local background offline,
  with overlays and markers kept visible. The refresh goes on `mem_a` via a
  second PR after the submission tag on `main`.

## Notes

- Previous count was 115 tests; 1 stub test for `compute_risk` was removed
  because the stub is now a real tool, and 71 new risk tests were added
  (185 total); F1 added 12 safety tests (197 total); T6 added 14 (211 total).
- T4 engine + tool added 95 tests (freshness/coverage/conflict/provenance/
  uncertainty, contract validation, input errors, determinism, schema lock)
  and removed 1 `run_quality_gate` stub case (305 total). The orchestrator
  wiring and its test remain pending Gate B approval, so T4 is not marked DONE.
- T5 added 51 tests: `backend/tests/unit/engines/test_distance_engine.py`
  (356 total). `backend/app/processing/point_extractor.py` `haversine_km` now
  clamps round-off so antipodal pairs give pi*R instead of NaN; no tool changed.
- Teampfl research alignment (reference only, no invented thresholds) is in
  `docs/plan/06_TEAMPFL_RESEARCH_ALIGNMENT.md`.
- T7 research (26 Dec 2026) recorded in `docs/agent_reports/T7.md`: only the
  3 Goa 2022 no-fishing polygons have official geometry (proposed for
  addition, pending Gate D); all other searched sources lack usable geometry
  (2026 monsoon bans, 12 nm/EEZ line, Mumbai port limits, NHO areas, TSS,
  Malvan official boundary).
- W1 (27 Dec 2026) added 24 tests: 8 in
  `backend/tests/unit/supervisor/test_orchestrator_quality_gate.py` and 16 in
  `backend/tests/unit/engines/test_official_zones.py` (**392 total**); scenarios
  13/13; compose build backend exit 0. Details in `docs/agent_reports/W1.md`.
- W3 (28 Dec 2026) added 22 tests in
  `backend/tests/unit/tools/test_pfz_tool.py` and removed 1 old `compute_pfz`
  stub case (**413 total**); scenarios 13/13; see `docs/agent_reports/W3.md`.
- W2 (28 Dec 2026) added 64 tests: 28 in
  `backend/tests/unit/engines/test_route_astar.py` and 36 in
  `backend/tests/unit/tools/test_route_tool.py`, replacing the last route stub
  case in `backend/tests/unit/tools/test_tools_contract.py` (**477 total**); scenarios 13/13; compose
  config/build backend exit 0; see `docs/agent_reports/W2.md`.
- W4 (28 Dec 2026) added 4 tests in
  `backend/tests/unit/test_scenarios_runner.py` (**481 total**); scenarios
  extended from 13 to 18 and 18/18 pass; `docs/references.md` filled;
  architecture/data_sources/geofence README updated; compose config/build
  backend exit 0; see `docs/agent_reports/W4.md`.
- W5 (28 Dec 2026) made no code/test changes (481 tests, 18/18 scenarios).
  Dry-run verification: clean clone at `83db2c5` passed; compose
  down -v/up --build healthy on 8010; real `/query` for conditions/risk/
  route/PFZ; frontend `tsc`/`next build`; browser UI + warning banner;
  internet-off and Redis-off drills passed. See
  `docs/RELEASE_CHECKLIST.md` and `docs/agent_reports/W5.md`.
- C4 (29 Dec 2026) moved test/scenario clocks to one manifest
  (`evaluation/fixture_clock.yaml`) via `backend/app/fixture_clock.py`, added 5
  tests (**486 total**), kept scenarios 18/18, and verified the full gate on an
  isolated C4 commit worktree; see `docs/agent_reports/C4.md`.
- C1 (29 Dec 2026) implemented land-endpoint snapping to the nearest GEBCO sea
  cell outside every zone within 15 km, with original/moved/distance and
  "not an official harbour or departure point" in `reason` and `limitations`;
  added 7 tests (**493 total**), scenarios 18/18, real Mumbai->Goa and
  Mumbai->Ratnagiri chat routes `ok` and under 3 s warm; see
  `docs/agent_reports/C1.md`.
- C2 (29 Dec 2026) surfaced route/PFZ `reason` and all tool limitations in
  chat caveats via a 21-line helper plus two calls in B's
  `backend/app/supervisor/response_assembler.py` (approved smallest diff);
  added 3 tests (**496 total**), scenarios 18/18, warnings stay first; see
  `docs/agent_reports/C2.md`.
- C3 (29 Dec 2026) changed only B's
  `frontend/src/components/map/MapView.tsx`: remote MapLibre style failure or
  4 s timeout switches to a plain local background style (`sources: {}`, no
  third-party data); marker and route/PFZ/geofence overlays stay visible in
  the viewport (`h-screen` + `md:sticky`); `npx tsc --noEmit` and
  `npx next build` exit 0; headless Chrome with `demotiles.maplibre.org`
  blocked showed local background, route/PFZ/geofence cards and marker, while
  online run kept remote style (`data-map-fallback="false"`, HTTP 200); see
  `docs/agent_reports/C3.md`.
- C5 (29 Dec 2026) made no code/test changes (496 tests, 18/18 scenarios):
  `docker compose down -v` + `up --build` healthy on 8010; real `/query`
  conditions/risk/route/PFZ checks (route `ok` 452.9595 km with C1 snap and
  C2 caveats; PFZ honest `insufficient_data`); online + network-blocked UI
  checks; internet-off and Redis-off drills; local and clean-clone full
  gates; updated `docs/RELEASE_CHECKLIST.md` with masked credential input and
  C4 single-manifest refresh; see `docs/agent_reports/C5.md`.
- Test history: T4 305 -> T5 356 -> W1 392 -> W3 413 -> W2 477 -> W4 481 -> W5 481 -> C4 486 -> C1 493 -> C2 496 -> C3 496 -> C5 496.
- The user's uncommitted edits (`.env.example`, `README.md`,
  `docs/demo_script.md`, and the 8010 parts of `docker-compose.yml` /
  `docs/api_guide.md`) are not committed by Developer A.
