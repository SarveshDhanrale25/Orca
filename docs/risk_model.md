# ORCA Risk Model — APPROVED (Gate A, 21 Dec 2026) and implemented

**Status:** Gate A approved by the user on 21 Dec 2026; implemented in
`backend/app/engines/rules/risk_thresholds.yaml`,
`backend/app/engines/rules/warning_precedence.yaml`,
`backend/app/engines/risk_engine.py` and `backend/app/tools/risk.py`.
**Model label (constant in every `RiskOutput`):**
`Proposed risk model - requires validation`.

Why this document exists: the risk indicator is safety-critical. Every band
comes from an official sea-state/wind class; every point value, the max-of-points
formula and the mapping to `low | moderate | high | severe` are **PROPOSED**
ORCA policy approved by the user at Gate A, not an official IMD/INCOIS risk
product. `docs/risk_model.md` and the YAML rules are kept in sync by a pytest
consistency test.

**Gate A changes from the 20 Dec draft:**
- Wave height above **4.0 m** is **severe** (approved change; WMO "very rough"
  and above, because this is a safety tool for small fishing boats and the
  INCOIS high wind-wave Warning level > 3.5 m already sits below it).
- Swell "heavy" (> 4.0 m) stays **high** (decision A2).
- Wind uses the 4-class cyclone scale in knots (decision A3).
- Wave period, gusts, visibility, rain rate and current speed are **unscored**
  and disclosed in `limitations` (decision A4).
- Warning precedence: `severe_warning` → at least `severe`; `warning` → at least
  `high`; `watch`/`advisory` → no forced level; warnings raise, never lower (A5).
- No usable scored factor → `risk_level=null`, `risk_score=null`,
  `status=insufficient_data`, never 0; an active warning does not invent a model
  level (A6).
- INCOIS director's presentation is accepted as a **secondary** source (A7);
  an official INCOIS web page was searched for on 21 Dec 2026 but the live
  official page exposes alert messages, not the threshold table.
- IMD press release 14 Nov 2026 stays **unused** (0 KB / HTTP 404; A8).

---

## 1. Official categories (as published, verified 20 Dec 2026)

### 1.1 Sea state by wave height (WMO and IMD agree)

Source: WMO Marine FAQ, "What is the Douglas scale and is it appropriate
terminology?" (https://community.wmo.int/node/36226, last updated 13 Oct 2026;
it cites WMO-No. 8, Guide to Meteorological Instruments and Methods of
Observation, Part II, Ch. 4). Boundary rule stated there: *"the exact bounding
length or height is included in the lower category, i.e. a sea of four meters is
described as rough."*

| Sea state | Wave height (m) |
|---|---|
| Calm (glassy) | 0 |
| Calm (rippled) | 0 – 0.1 |
| Smooth (wavelets) | 0.1 – 0.5 |
| Slight | 0.5 – 1.25 |
| Moderate | 1.25 – 2.5 |
| Rough | 2.5 – 4 |
| Very rough | 4 – 6 |
| High | 6 – 9 |
| Very high | 9 – 14 |
| Phenomenal | over 14 |

IMD "Terms and terminologies" (17 Sep 2026,
https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf), p. 2 §6
"High waves": Moderate 1.25–2.5; Rough 2.5–4; Very Rough 4.0–6.0; High 6.0–9.0;
Very High 9.0–14.0; Phenomenal over 14.0 m. Same bands.

### 1.2 Swell height (WMO)

Same WMO FAQ page:

| Swell height | Range |
|---|---|
| Low | 0 – 2 m |
| Moderate | 2 – 4 m |
| Heavy | over 4 m |

(Swell length classes on the same page — Short 0–100 m, Average 100–200 m, Long
over 200 m — are not used: ORCA does not fetch wavelength.)

### 1.3 Wind speed (IMD)

IMD "Terms and terminologies" (17 Sep 2026), p. 3 §10 "Wind speed": `< 20 KT`;
`20–33 KT with no cyclonic disturbance`; `20–33 KT along with any cyclonic
disturbance (depression/deep depression)`; `≥ 34 KT`. Conversion given there:
1 knot (KT) = 1.85 kmph.

IMD "Cyclone Warning in India: Standard Operation Procedure"
(https://mausam.imd.gov.in/imd_latest/contents/pdf/cyclone_sop.pdf), p. 32
Table 1.3 "Marine impact of cyclonic disturbances" (wind kmph / knots, sea
condition, wave height, action for fishermen):

| Disturbance (wind kmph / knots) | Sea condition | Wave height (m) | Action suggested |
|---|---|---|---|
| Depression (31–40 / 17–21) and (41–49 / 22–27) | Moderate → Rough | 1.25–2.5 and 2.5–4.0 | Fishermen advised not to venture into the open seas |
| Deep Depression (50–61 / 28–33) | Very Rough | 4.0–6.0 | Fishermen advised not to venture into the open seas |
| Cyclonic Storm (62–87 / 34–47) | High | 6.0–9.0 | Total suspension of fishing operations |
| Severe Cyclonic Storm (88–117 / 48–63) | Very High | 9.0–14.0 | Total suspension of fishing operations |
| Very Severe Cyclonic Storm (118–167 / 64–90) | Phenomenal | over 14.0 | Total suspension of fishing operations |
| Extremely Severe (168–221 / 91–119) | Phenomenal | over 14.0 | Total suspension of fishing operations |
| Super Cyclonic Storm (222+ / 120+) | Phenomenal | over 14.0 | Total suspension of fishing operations |

IMD Terms p. 1 §2 gives the same cyclone classes: Low Pressure Area < 17 kt
(< 31 kmph); Depression 17–27 kt (31–49 kmph); Deep Depression 28–33 kt
(50–61 kmph); Cyclonic Storm 34–47 kt (62–88 kmph); and stronger.

### 1.4 INCOIS early-warning criteria — SECONDARY source

> **Secondary — replace with an official INCOIS web page if found** (Gate A A7).
> Source checked 21 Dec 2026: Dr. T.M. Balakrishnan Nair (Group Director &
> Scientist G, INCOIS, Hyderabad), "Societal applications of S2S Predictions for
> Ocean and Coasts", slide 7 "Warning Criteria / Generation-Early Warning
> Services Threshold Values of parameters Approved Standard Operating Procedure"
> (https://tropmet.res.in/erpas/s2s/presentation/Balakrishnan.pdf, retrieved
> 20 Dec 2026). The official INCOIS advisories page
> (https://incois.gov.in/site/services/hwa.jsp) was also opened on 21 Dec 2026:
> it is the live High Wave/Swell Surge Advisories page but does not publish the
> threshold table, so the presentation remains secondary.

| INCOIS service | Published threshold (secondary) |
|---|---|
| Storm Surge | Surge height > 0.5 m |
| High Wind Wave Alert | Wind wave height 3.0–3.5 m (Alert); > 3.5 m (Warning) |
| High Swell Wave Alert | Swell height 2.5–3.0 m (Alert); > 3.0 m (Warning) |
| Swell Surge (Kallakadal) Alert | Swell period > 18 s |
| Kondalkattu Alert | Sudden wind-speed increase to 25 m/s within < 3 hours |
| Perigean Tidal Flooding Alert | Spring tide coinciding with moon perigee |

Cross-check: the live INCOIS advisories endpoint used by the official
`Alerts.html` page (`hwassalatestdata`, fetched 20 Dec 2026) returned
`SWELL SURGE WATCH` (Yellow, severity Minor) and `SWELL SURGE ALERT` (Orange,
severity Severe); its `HWAJson` list (high wind wave) was empty that day.
These INCOIS criteria explain when official alerts are issued; in ORCA they
enter through official warnings (precedence), not as factor thresholds.

### 1.5 Sources that are NOT used

- IMD press release 14 Nov 2026 (index entry 5489,
  `https://internal.imd.gov.in/press_release/20261114_pr_5489.pdf`) is shown on
  the official index as **0 KB** and returns HTTP 404. Its contents are **not
  used** (Gate A A8). If the PDF is supplied later it can be added in a new
  revision.
- The IMD Mumbai fishermen bulletin (T6) is handled separately as a curated
  official warning after the user uploads the PDF; its wording is not assumed
  here.

---

## 2. Approved mapping to ORCA `low | moderate | high | severe`

Boundary convention:

- **Wave / swell height:** upper bound belongs to the lower category (WMO rule:
  4 m is *Rough*, so the next band starts strictly above it).
- **Wind speed:** lower bound is inclusive (IMD table: 17 kt is already a
  depression, 28 kt a deep depression, 34 kt a cyclonic storm).
- **Unit conversion:** 1 kt = 1852 m / 3600 s = 0.514444… m/s exactly, so
  1 m/s = 3600/1852 = 1.9438444924406 kt. Boundaries are not rounded in the
  middle: 17 kt = 8.745556 m/s, 28 kt = 14.404444 m/s, 34 kt = 17.491111 m/s.
  The engine's 1e-6 kt comparison tolerance only absorbs binary float / 6-decimal
  boundary notation; no output value is rounded.

### 2.1 Scored factors (3) — synchronised with `risk_thresholds.yaml`

| YAML factor | Bounds | Band (`text`) | ORCA level | Points | Official/source |
|---|---|---|---|---|---|
| `wave_height_m` | `upper_inclusive` | ≤ 1.25 m | low | 0 | WMO Marine FAQ; IMD Terms (17 Sep 2026) p.2 §6 |
| `wave_height_m` | `upper_inclusive` | > 1.25–2.5 m | moderate | 25 | WMO Marine FAQ; IMD Terms (17 Sep 2026) p.2 §6 |
| `wave_height_m` | `upper_inclusive` | > 2.5–4.0 m | high | 50 | WMO Marine FAQ; IMD Terms p.2 §6; INCOIS High Wind Wave Alert 3.0–3.5 m / Warning >3.5 m lies in this band (secondary) |
| `wave_height_m` | `upper_inclusive` | > 4.0 m | severe | 75 | WMO Marine FAQ; IMD Terms p.2 §6; Gate A (21 Dec 2026) raised >4.0 m to severe for small fishing boats |
| `swell_height_m` | `upper_inclusive` | ≤ 2.0 m | low | 0 | WMO Marine FAQ (swell height classes) |
| `swell_height_m` | `upper_inclusive` | > 2.0–4.0 m | moderate | 25 | WMO Marine FAQ (swell height classes) |
| `swell_height_m` | `upper_inclusive` | > 4.0 m | high | 50 | WMO Marine FAQ (swell height classes); Gate A A2 kept heavy swell as high |
| `wind_speed_kt` | `lower_inclusive` | < 17 kt | low | 0 | IMD Terms (17 Sep 2026) p.1 §2, p.3 §10 |
| `wind_speed_kt` | `lower_inclusive` | 17–< 28 kt | moderate | 25 | IMD Terms p.1 §2; IMD Cyclone SOP p.32 Table 1.3 |
| `wind_speed_kt` | `lower_inclusive` | 28–< 34 kt | high | 50 | IMD Terms p.1 §2; IMD Cyclone SOP p.32 Table 1.3 |
| `wind_speed_kt` | `lower_inclusive` | ≥ 34 kt | severe | 75 | IMD Terms p.1 §2; IMD Cyclone SOP p.32 Table 1.3 |

`wind_speed_kt` is the YAML rule key; the contract measurement is
`wind_speed_ms` (m/s). The engine converts the incoming m/s value with
`factor: 1.9438444924406` for band selection and keeps the original
`Measurement` (`value` in m/s, `unit: "m/s"`, original `evidence_ids`) in
`factors[].measurement`. The reason text shows both m/s and kt.

### 2.2 Unscored variables (Gate A A4)

These variables are never scored because no official threshold was adopted for
them. Each is listed in `RiskOutput.limitations` as
`"<name> is not scored: no official threshold adopted."` and is never counted
as zero.

| Variable | Why not scored |
|---|---|
| `wave_period_s` (peak period Tp) | No official threshold for peak wave period. INCOIS's criterion is for **swell period > 18 s** (swell surge), and the dataset does not provide swell period. |
| `wind_gust_ms` | No official gust threshold found; IMD wind classes are for sustained wind. |
| `visibility_km` | No official marine visibility threshold found in the reviewed sources. |
| `rain_rate_mm_h` | IMD Terms p.2 §8 defines rainfall classes per 24 h (heavy ≥ 5 cm, very heavy ≥ 10, extremely heavy ≥ 15), not mm/h; the unit does not match the forecast variable. |
| `current_speed_ms` | No official threshold found in the reviewed sources. |

---

## 3. Approved score and level formula

- Each scored factor contributes the **points of its band** (0, 25, 50 or 75).
- `risk_score` = **maximum** of the points over the scored factors actually
  present (0–100 scale; this model produces 0, 25, 50 or 75, or a raised value
  from an official-warning override).
- `risk_level` from `risk_score`:

| Score range | ORCA level |
|---|---|
| 0–24 | low |
| 25–49 | moderate |
| 50–74 | high |
| 75–100 | severe |

- **Why maximum:** risk is driven by the worst present condition; a strong wind
  or high wave must not be averaged down by a calm factor. The rule is simple,
  monotonic and deterministic. Weighted average / sum were rejected because
  they could dilute a severe hazard and weights would be invented numbers.

**Missing-factor handling:**

- A scored factor with no value (or an invalid value/unit) is omitted from the
  maximum and named in `limitations`.
- **Zero is a real value**, not "missing" (`0.0 m` wave is scored as low).
- If **no** scored factor has a value: `risk_level = null`, `risk_score = null`,
  `factors = []`, `status = "insufficient_data"`; never 0.
- **Determinism:** the engine is a pure function of `(conditions, hazards,
  warnings, rules)` with no I/O, clock or randomness; input dictionaries are not
  mutated.

---

## 4. Approved official-warning precedence (Gate A A5/A6)

Severity vocabulary already in the repo (CAP severity via SACHET;
`docs/data_sources.md`): `Minor → advisory`, `Moderate → watch`,
`Severe → warning`, `Extreme → severe_warning`.

| Severity | Minimum ORCA level | Minimum score |
|---|---|---|
| `severe_warning` | severe | 75 |
| `warning` | high | 50 |
| `watch` | none (context only) | — |
| `advisory` | none (context only) | — |

Rules implemented in `warning_precedence.yaml` and `risk_engine.py`:

1. Only **active, region-relevant** warnings returned by `get_weather_hazards`
   for the requested time count (the engine has no clock and assumes its
   `warnings` argument is already filtered).
2. A warning can **raise** the model's level, never lower it. If the model level
   is already at or above the forced minimum, the level stays unchanged.
3. `official_warning_override.applied = true` only when the override actually
   raised the level; then `warning_id` is the qualifying warning with the highest
   forced level (ties: latest `valid_from`, then `warning_id` for determinism)
   and `model_level_before_override` records the model level before the raise.
   When `applied = false`, `warning_id` and `model_level_before_override` are
   `null`.
4. If no scored factor is usable, the result stays `risk_level = null`,
   `risk_score = null`, `status = insufficient_data`; the active official
   warning is still returned separately by `get_weather_hazards` / B's response
   (Gate A A6). The override does not invent a model level from nothing.
5. Rationale: IMD Cyclone SOP p.32 Table 1.3 escalates from "advised not to
   venture" (Depression/Deep Depression) to "total suspension of fishing
   operations" (Cyclonic Storm and above), matching the high/severe minimums.
6. Fail-closed configuration (F1a, 26 Dec 2026): a missing, empty or malformed
   `warning_precedence` block raises inside the pure engine, so
   `compute_risk` returns a contract-valid `status: error` envelope instead of
   silently applying no override.
7. Malformed warning entries (not mappings) and warnings with a missing or
   unknown severity are disclosed in `limitations` and not applied; a known
   `watch`/`advisory` warning is valid context only (no limitation).

---

## 5. Contract shape and tool behaviour

Per `contracts/schemas/engine_io.schema.json` (`RiskOutput`):
`risk_level`, `risk_score`, `factors[]` (each with `factor`, `measurement`
preserving the original value/unit/evidence ids, `threshold_text`, `points`,
`reason`), `official_warning_override {applied, warning_id,
model_level_before_override}`, constant `model_label`, plus envelope fields.

`compute_risk(lat, lon, time)` calls the public facade
`get_ocean_conditions` and `get_weather_hazards` (so cache, fixtures, evidence
and warning filtering behave identically), merges evidence deduplicated by
`evidence_id`, runs the pure engine and returns a contract-valid envelope:

- `status` is the worst input status (`error > insufficient_data > partial > ok`)
  and is never upgraded to `ok`; when no scored factor exists it is
  `insufficient_data`. Invalid input / internal failure returns `status: error`
  and never raises.
- `evidence` is the union of the input evidence; every scored measurement
  references evidence present in that union.
- `limitations` combines input-tool limitations and engine limitations
  (missing/invalid scored factors, all unscored variables, and malformed or
  unknown-severity warnings per F1a).
- `reason` is plain language; `model_label` is always
  `"Proposed risk model - requires validation"`.

---

## 6. Gate A approval record (21 Dec 2026)

| ID | Decision |
|---|---|
| A1 | Wave bands: ≤1.25 low, >1.25–2.5 moderate, >2.5–4.0 high, >4.0 severe. |
| A2 | Swell heavy (>4 m): high (not severe). |
| A3 | Wind: 4-class cyclone scale (<17, 17–<28, 28–<34, ≥34 kt). |
| A4 | Wave period, gusts, visibility, rain rate and current speed are unscored and disclosed in limitations. |
| A5 | Warning precedence: `severe_warning`→≥severe, `warning`→≥high, `watch`/`advisory`→no forced level; warnings raise, never lower. |
| A6 | No scored factor → null level/score and `insufficient_data`, never 0; warnings do not invent a level. |
| A7 | INCOIS director's presentation accepted as **secondary** source; look for an official INCOIS page (checked 21 Dec 2026, page found but no threshold table). |
| A8 | IMD 14 Nov 2026 press release stays unused (0 KB / HTTP 404). |

---

## 7. Sources (accessed 20–21 Dec 2026)

1. WMO, Marine FAQ — https://community.wmo.int/node/36226 (Douglas scale / sea
   state and swell height classes; cites WMO-No. 8 Part II Ch. 4).
2. IMD, "Terms and terminologies", 17 Sep 2026 —
   https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf (p. 1
   §2 cyclone classes; p. 2 §6 high waves; p. 3 §10 wind speed; p. 2 §8
   rainfall; p. 3 §9 risk definition).
3. IMD, "Cyclone Warning in India: Standard Operation Procedure" —
   https://mausam.imd.gov.in/imd_latest/contents/pdf/cyclone_sop.pdf (p. 32
   Table 1.3 marine impact of cyclonic disturbances).
4. T.M. Balakrishnan Nair (INCOIS), "Societal applications of S2S Predictions
   for Ocean and Coasts", slide 7 "Warning Criteria" —
   https://tropmet.res.in/erpas/s2s/presentation/Balakrishnan.pdf
   (**secondary** source; replace with an official INCOIS web page if found).
5. INCOIS High Wave/Swell Surge advisories page —
   https://incois.gov.in/site/services/hwa.jsp (checked 21 Dec 2026; live alert
   text, no threshold table published there).
6. INCOIS High Wave/Swell Surge advisories endpoint (used by
   https://incois.gov.in/site/services/Alerts.html) —
   https://sarat.incois.gov.in/incoismobileappdata/rest/incois/hwassalatestdata.
7. IMD press release 14 Nov 2026 —
   https://internal.imd.gov.in/press_release/20261114_pr_5489.pdf (**unused**:
   0 KB / HTTP 404 on 20 Dec 2026; Gate A A8).
