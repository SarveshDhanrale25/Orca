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
| T6 bulletin | TODO | | Gate C (PDF upload) |
| T4 quality gate | TODO | | Gate B (orchestrator change) |
| T5 distance engine | TODO | | |
| T7 official geofence data | TODO | | Gate D |
| T8 closing PR | TODO | | |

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

## Open gates

- **Gate B (T4):** approve the exact `backend/app/supervisor/orchestrator.py`
  diff before B's file is edited. Full diff will be shown with T4.
- **Gate C (T6):** user downloads the latest IMD Mumbai fishermen bulletin and
  uploads the PDF with download date/time.
- **Gate D (T7):** user approves the official-geofence candidate table before
  any zone is added.

## Notes

- Previous count was 115 tests; 1 stub test for `compute_risk` was removed
  because the stub is now a real tool, and 71 new risk tests were added
  (185 total).
- The user's uncommitted edits (`.env.example`, `README.md`,
  `docs/demo_script.md`, and the 8010 parts of `docker-compose.yml`) are not
  committed by Developer A.
