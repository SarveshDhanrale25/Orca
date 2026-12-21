# T3B — Risk engine and `compute_risk`

**Date:** 21 Dec 2026 · **Branch:** `mem_a` (pushed as `cf4bc87`) · **Gate A:**
approved 21 Dec 2026 (Part 1B §S3).

## Task report

**Goal:** turn the approved risk policy into a pure, deterministic engine and
the public `compute_risk(lat, lon, time)` tool so B's risk answers come from
sourced thresholds and never guess when data is missing.

**Files changed**

| Path | Change | Purpose |
|---|---|---|
| `backend/app/engines/rules/risk_thresholds.yaml` | new content | Approved wave/swell/wind bands, score→level bands, PROPOSED header, sources, unscored list. |
| `backend/app/engines/rules/warning_precedence.yaml` | new content | Approved `severe_warning`→severe/75, `warning`→high/50, `watch`/`advisory` context only. |
| `backend/app/engines/risk_engine.py` | implemented | Pure `compute(conditions, hazards, warnings, rules)`; no I/O, clock or mutation. |
| `backend/app/tools/risk.py` | new | `compute_risk` facade wrapper: calls both public facade tools, dedupes evidence, worst-of status, valid error envelope. |
| `backend/app/tools/__init__.py` | modified | Export real `compute_risk`. |
| `backend/app/tools/stubs.py` | modified | Remove the `compute_risk` stub. |
| `backend/requirements.txt`, `backend/pyproject.toml` | modified | Add `pyyaml>=6.0` for YAML rule loading. |
| `backend/tests/unit/engines/test_risk_engine.py` | new | 58 cases: band edges, precedence matrix, missing/zero, determinism, YAML↔doc sync. |
| `backend/tests/unit/tools/test_risk_tool.py` | new | 13 cases: contracts in all statuses, facade calls, evidence dedupe, warning override, end-to-end `handle_query`. |
| `backend/tests/unit/tools/test_tools_contract.py` | modified | Drop the removed risk stub parametrization; remove an unused import in the touched file. |
| `docs/risk_model.md` | final | Gate A approved tables, sources, INCOIS secondary note, IMD 404 note, contract/tool behaviour. |
| `docs/architecture.md` | modified (in T2 commit) | Records Gate A decisions and T3B implementation choices; limitations updated. |
| `docs/agent_progress.md` | new | S1.3 progress table, approved decisions, open gates. |

**Design decisions**

1. **Pure engine + thin tool wrapper.** The engine loads no files and reads no
   clock; `tools/risk.py` loads both YAML rules and calls the public facade
   functions (`get_ocean_conditions`, `get_weather_hazards`) so cache, fixtures,
   evidence and warning filtering are identical to a conditions query.
2. **Wind key is `wind_speed_kt`.** Official IMD classes are in knots; the
   contract variable stays `wind_speed_ms`. The engine converts m/s → knots with
   `3600/1852 = 1.9438444924406` for band selection and preserves the original
   `Measurement` (m/s + evidence ids) in each factor.
3. **Boundary rule.** Waves/swell use `upper_inclusive` (WMO: 4.0 m is rough);
   wind uses `lower_inclusive` (17 kt is already a depression) with a 1e-6 kt
   comparison tolerance only for binary-float / 6-decimal boundary notation.
   No value is rounded in the engine or output; rounding is only for display
   text.
4. **Score = maximum of present scored-factor points.** Missing/invalid factors
   are omitted and disclosed; 0.0 is a real measured value. No usable factor →
   null level/score and `insufficient_data`, even if an active warning exists
   (Gate A6).
5. **Warnings raise, never lower.** Only `warning`/`severe_warning` force a
   minimum level/score; ties break by highest forced level, latest `valid_from`,
   then `warning_id`. `official_warning_override` records `applied`,
   `warning_id` and `model_level_before_override` only when a level was
   actually raised; otherwise `applied:false` with null ids.
6. **Status honesty.** `status` is the worst of the two input tools
   (`error > insufficient_data > partial > ok`); the engine never upgrades
   `partial` to `ok`. Invalid input, facade exceptions and engine errors return
   a contract-valid `error` envelope and never raise.
7. **Unscored variables are always disclosed** in `limitations`:
   `wave_period_s`, `wind_gust_ms`, `visibility_km`, `rain_rate_mm_h`,
   `current_speed_ms`.

**Tests added (71 collected cases)**

`backend/tests/unit/engines/test_risk_engine.py` (58 cases):

- `test_wave_band_edges` — 0.0, 1.25, 1.2501, 2.5, 2.5001, 4.0, 4.0001, 10.0
- `test_factor_measurement_keeps_original_value_unit_and_evidence`
- `test_swell_band_edges` — 2.0, 2.0001, 4.0, 4.0001, 8.0
- `test_wind_band_edges_in_metres_per_second` — 8.7455, 8.745556, 14.404444, 17.491111
- `test_wind_exact_conversion_boundaries_are_lower_inclusive` — exact 17/28/34 kt
- `test_wind_just_below_a_boundary_stays_in_the_lower_band`
- `test_wind_conversion_is_metres_per_second_times_3600_over_1852`
- `test_max_of_points_never_lets_calm_factors_dilute_a_hazard`
- `test_moderate_and_severe_combinations`
- `test_level_from_score_bands` — 0/24/25/49/50/74/75/100 and None
- `test_warning_precedence_matrix` — 4 severities × 4 model levels
- `test_highest_severity_wins_and_ties_are_deterministic`
- `test_all_factors_missing_gives_nulls_not_zero`
- `test_active_warning_does_not_invent_a_level_when_no_factor_is_usable`
- `test_one_missing_factor_is_disclosed_and_zero_is_a_real_value`
- `test_invalid_negative_and_wrong_unit_are_not_scored`
- `test_determinism_and_no_input_mutation`
- `test_yaml_rules_and_risk_doc_are_consistent`

`backend/tests/unit/tools/test_risk_tool.py` (13 cases):

- `test_compute_risk_ok_is_contract_valid_and_traceable`
- `test_compute_risk_partial_when_warning_confirmation_is_missing`
- `test_compute_risk_all_factors_missing_is_insufficient_data_with_nulls`
- `test_compute_risk_bad_input_returns_valid_error_envelope` — 4 parametrized bad inputs
- `test_compute_risk_never_raises_if_a_facade_crashes`
- `test_compute_risk_calls_the_public_facade_functions`
- `test_evidence_is_deduped_by_evidence_id`
- `test_active_official_warning_raises_the_risk_and_is_recorded`
- `test_active_warning_without_any_factor_keeps_nulls_per_gate_a6`
- `test_risk_question_through_handle_query_with_fixtures` — fixtures + `DEMO_NOW_IST=2026-12-06T08:00:00+05:30`, active Extreme warning, override, response key order (`warnings` before `risk`), model-label caveat.

**Sources used**

- WMO Marine FAQ, <https://community.wmo.int/node/36226> — sea-state and swell
  height classes, upper-bound-in-lower-class rule.
- IMD “Terms and terminologies”, 17 Sep 2026,
  <https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf> — p.1
  §2 cyclone wind classes, p.2 §6 wave classes, p.3 §10 wind speed.
- IMD “Cyclone Warning in India: Standard Operation Procedure”,
  <https://mausam.imd.gov.in/imd_latest/contents/pdf/cyclone_sop.pdf> — p.32
  Table 1.3 marine impact/fishing action.
- INCOIS High Wave/Swell Surge alert criteria from the director’s presentation
  (secondary; Gate A A7) and live advisories page
  <https://incois.gov.in/site/services/hwa.jsp> (checked 21 Dec 2026: alert
  text only, no threshold table).
- IMD 14 Nov 2026 press release — 0 KB / HTTP 404; recorded as unused in
  `docs/risk_model.md` (Gate A A8).

## GATE RESULTS (T3B)

- **G1 — full backend tests:** `185 passed in 14.74s` (was 115; the removed
  stub parametrization accounts for −1, and 71 new risk cases were added).
- **G2 — new tests:** `71 tests collected in 0.85s` across the two new risk
  test files; names listed above.
- **G3 — contract validation:** `RiskOutput` validated for `ok`, `partial`,
  `insufficient_data`, `error`; every scored measurement references evidence
  present in the merged evidence list. **OK**.
- **G4 — determinism / immutability:** `test_determinism_and_no_input_mutation`
  and deterministic tie-break test pass. **OK**.
- **G5 — compile/lint:** `compileall` exit 0; `pyflakes` on all touched
  app/test files exit 0. Full `scripts` scan reports only the pre-existing
  unused `ZoneInfo` import in B's `scripts/run_scenarios.py` (file untouched).
- **G6 — secrets:** patterns scan found no matches; no tracked `.env` file
  (`git ls-files` check). **OK**.
- **G7 — Docker:** daemon 29.10.1 running; `docker compose config --quiet`
  exit 0; `docker compose build backend` exit 0. **OK**.
- **G8 — frontend untouched:** no `frontend/` files changed. **OK**.
- **G9 — scenarios:** `13/13 scenarios passed`.
- **G10 — git hygiene:** T1, T2 and T3B committed separately; only user’s
  `.env.example`, `README.md`, `docs/demo_script.md` and the remaining 8010
  parts of `docker-compose.yml` / `docs/api_guide.md` stay unstaged; no
  `__pycache__` or large blobs. **OK**.
- **G11 — docs:** `docs/risk_model.md` matches YAML via consistency test;
  `docs/architecture.md` paths checked (0 missing); `docs/agent_progress.md`
  created. **OK**.
- **G12 — comments:** every new module/function has a docstring; every
  threshold cites a source; every proposed value is marked PROPOSED with the
  Gate A date; every test has a one-line docstring. **OK**.

## Known limits

- T4 quality gate, T5 distance engine, T6 bulletin intake and T7 official
  geofence data are not started; T8 closing comes last.
- B’s planner runs only `compute_risk` for a risk intent, and B’s assembler
  reads top-level warnings/evidence from `get_weather_hazards`, so for a
  risk-only question today: the risk object contains the override and warning
  evidence and the response has the `warnings` slot before `risk`, but the
  top-level `warnings` list is empty. Fixing that needs a small B change;
  proposed with Gate B in T4, not edited without approval.
- The risk policy points/score/levels are PROPOSED ORCA policy approved by the
  user; they are not an official IMD/INCOIS risk product.

## Open ASK gates

- **Gate C (T6):** user downloads the latest IMD Mumbai fishermen bulletin and
  uploads the PDF with download date/time.
- **Gate B (T4):** approve the exact orchestrator diff before any B file edit.
- **Gate D (T7):** approve the official-geofence candidate table.

## What I am NOT sure about

- Whether the 1e-6 kt boundary tolerance in `risk_thresholds.yaml` is
  acceptable long-term or should be removed once boundary inputs are always
  supplied at full precision; it is documented and only affects values within
  ~0.0005 m/s of 17/28/34 kt.
- Whether B’s risk-only response should surface top-level `warnings`/`evidence`
  from `compute_risk`; I did not change B’s code and will propose it with Gate B.
- The tests use synthetic fixture values plus the committed 6–9 Dec 2026
  fixtures; they do not validate against a fresh live Copernicus/Open-Meteo
  download, which belongs to the later refresh/freeze step.
- Whether INCOIS publishes an official threshold table on another page; the
  live page checked 21 Dec 2026 only showed alert text, so the presentation is
  still marked secondary.
