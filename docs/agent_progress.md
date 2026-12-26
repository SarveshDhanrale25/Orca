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
| T4 quality gate | IN PROGRESS | Engine + tool DONE, 305 tests (26 Dec 2026): `backend/app/quality_gate/` checks, `backend/app/tools/quality.py`, stub removed | Gate B: exact `backend/app/supervisor/orchestrator.py` diff shown 26 Dec 2026, awaiting approval before editing |
| T5 distance engine | DONE | 356 tests, scenarios 13/13 (26 Dec 2026); `docs/agent_reports/T5.md` | - |
| T7 official geofence data | IN PROGRESS | Gate D research done 26 Dec 2026: candidate table in `docs/agent_reports/T7.md`; 3 Goa 2022 no-fishing polygons usable; other sources lack official geometry | Gate D (approve candidate table before adding zones); official Malvan boundary file |
| T8 closing PR | TODO | | |
| P1 PFZ engine | TODO | | Gate E (official INCOIS methodology) |
| P2 route engine | TODO | | Gate F (official land/depth data) |
| P3 scenarios/docs | TODO | | |
| P4 PostGIS | TODO | | start only after P1–P3 green; schedule ask |
| P5 freeze | TODO | | ask demo date |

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

- **Gate B (T4):** Gate B approved in principle (26 Dec 2026); the exact
  `backend/app/supervisor/orchestrator.py` diff was shown to the user on
  26 Dec 2026 and awaits approval before editing that file. Developer A's
  T4 files (quality gate engine + tool + tests + docs) are complete and green.
- **Gate C (T6):** RESOLVED for data (26 Dec 2026) - agent checked
  `mausam.imd.gov.in/mumbai/mcdata/fisherman.pdf` first (HTTP 200, but stale
  9 Sep 2026 PDF) and curated the current official RSMC New Delhi PDF (25 Dec
  2026 2100 IST, valid 25-29 Dec 2026) into
  `data/fixtures/warnings/curated.json` with full provenance; details in
  `docs/agent_reports/T6.md`. Remaining non-blocking ask: NDMA SACHET policy
  page has an empty copyright section and no explicit reuse licence, so the
  user was asked whether public-feed use with source links is acceptable for
  the demo or written permission is required.
- **Gate D (T7):** candidate table delivered 26 Dec 2026 in
  `docs/agent_reports/T7.md` (research only; `data/geofences/zones.geojson` unchanged). Only
  the 3 Goa 2022 no-fishing polygons (Areas A/B/C) are proposed for addition
  (`restricted`, `verified:true`). No official geometry exists in hand for the
  2026 monsoon bans (Central/Maharashtra; no Goa 2026 order located), the
  12 nm/EEZ line (baseline points only), Mumbai port limits (only the PLA
  anchorage rectangle), NHO exercise/danger areas, or TSS. Platform 500 m
  designated areas (S.O. 135(E) 2009 as amended by S.O. 2565(E) 2025) have
  official point coordinates and a 500 m rule but no official polygon; the
  124 in-region WGS-84 Table A points could only be added as derived 500 m
  circles flagged `verified:false` if the user approves. Malvan official
  boundary is still missing; the approximate box stays `verified:false`.
- **Gate E (P1):** find and cite official INCOIS PFZ methodology/numbers;
  stop before PFZ code.
- **Gate F (P2):** official land/depth data (recommend GEBCO subset lon
  70.5–74.5, lat 14.5–19.5), exact download steps/licence and approved safe
  depth/vessel draft; stop before route code.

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
- The user's uncommitted edits (`.env.example`, `README.md`,
  `docs/demo_script.md`, and the 8010 parts of `docker-compose.yml` /
  `docs/api_guide.md`) are not committed by Developer A.
