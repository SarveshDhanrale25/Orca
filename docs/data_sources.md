# Data sources (Developer A)

Last verified: 28 Dec 2026 (GEBCO_2026 added 28 Dec 2026; Copernicus/Open-Meteo dataset IDs verified 5 Dec 2026; official warnings/bulletin re-checked 26 Dec 2026; W3/W4 updates 28 Dec 2026). Region: Mumbai to Goa, lon 70.5-74.5, lat 14.5-19.5 (`backend/app/catalog/source_registry.py`).
All times in ORCA are IST (`+05:30`). Providers publish UTC; `backend/app/processing/normaliser.py` converts once.

## How data reaches the app
`scripts/refresh_data.py` downloads the region into `data/processed/` (live cache, git-ignored). Tools read from disk,
never from the internet (a Copernicus call takes about 6 s). If no cache exists, `data/fixtures/` (a frozen copy of the
same format) is used and every evidence object says `is_fixture: true`. `DATA_MODE=auto|live|fixtures` controls this.
The GEBCO_2026 land/water grid is a static committed fixture in `data/fixtures/gebco/` (no scheduled refresh job); the
connector checks `data/processed/gebco/` first, then `data/fixtures/gebco/`.

## Sources in use
| Source | What we take | Dataset (verified 5 Dec) | Step / resolution | Licence |
|---|---|---|---|---|
| Copernicus Marine | waves | `cmems_mod_glo_wav_anfc_0.083deg_PT3H-i` | 3 h, ~9 km | free, credit CMEMS |
| Copernicus Marine | currents, temperature (0.49 m) | `cmems_mod_glo_phy_anfc_0.083deg_PT1H-m` | 1 h, ~9 km | free, credit CMEMS |
| Copernicus Marine | chlorophyll | `cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m` | daily mean, ~28 km | free, credit CMEMS |
| Open-Meteo | wind, gusts, rain, visibility | forecast API, 0.25 deg grid of points | 1 h | CC BY 4.0, **non-commercial only** |
| GEBCO_2026 Grid (Nippon Foundation-GEBCO Seabed 2030 Project) | land/water mask only (`elevation` < 0 m is water) | `GEBCO_2026` CEDA THREDDS subset, DOI `10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa` | 15 arc-sec (~460 m); committed subset N 19.5, S 14.5, W 70.5, E 74.5 | public domain; **not for navigation/safety at sea** (grid warning) |

**Open-Meteo credit:** the UI must show "Weather data by Open-Meteo.com" with a link wherever its values appear.
Free limit: fewer than 10,000 calls per day. One refresh uses 357 points.

## Variable definitions (the contract in plain words)
| Contract name | Source variable | Meaning |
|---|---|---|
| `wave_height_m` | VHM0 | significant wave height (Hm0), m |
| `wave_period_s` | VTPK | **peak** period (Tp), s |
| `wave_direction_deg` | VMDR | direction waves come **from**, deg clockwise from north |
| `swell_height_m` | VHM0_SW1 | primary swell height, m |
| `current_speed_ms`, `current_direction_deg` | uo, vo | derived; direction the water flows **toward** |
| `sea_surface_temperature_c` | thetao | **model** potential temperature at 0.49 m, not satellite skin temperature |
| `chlorophyll_mg_m3` | chl | total chlorophyll, mg/m3 |
| `wind_speed_ms`, `wind_gust_ms` | wind_speed_10m, wind_gusts_10m | at 10 m, m/s (B shows km/h and knots) |
| `wind_direction_deg` | wind_direction_10m | direction wind blows **from** |
| `rain_rate_mm_h` | precipitation | sum over the preceding hour, mm |
| `visibility_km` | visibility | source gives metres, converted to km |

## Rules the code follows
- A point on land or a coast cell snaps to the nearest ocean cell within max(15 km, 1.5 x the dataset cell size): 15 km for the 9 km datasets, 42 km for chlorophyll (`SNAP_MAX_KM`, `SNAP_RESOLUTION_FACTOR`). The cell used is reported in
  the evidence and in `limitations`. Farther than that: `insufficient_data`.
- The nearest time step is used if it is within half a step (plus 5 min). The evidence `valid_at` shows the real time used.
- Confidence is `medium` at best (model forecasts). It drops to `low` when snapped, stale, or the time is a quarter step off.
- Freshness: cache up to 12 h = fresh, up to 36 h = aging, older = stale. Fixtures are `unknown` on purpose.
- A missing value is `null`, never a guess.

## Route data use (W2, Gate F approved 28 Dec 2026)
`compute_route` uses Copernicus waves (`VHM0`) and Open-Meteo wind (`wind_speed_10m`) resampled onto the GEBCO grid
(nearest valid ocean cell for waves within the normal snap rule; nearest Open-Meteo point within 30 km for wind), the
GEBCO_2026 land mask, active geofence zones (see below) and official warnings (place-name text match). Cost penalties
use ONLY the approved risk YAML bands (`backend/app/engines/rules/risk_thresholds.yaml`):
`wave_penalty = distance_km * wave_points/100`, wind points into `hazard_penalty` the same way, `current_penalty = 0`.
Missing wave or wind values are never guessed or penalised and make the tool `status: partial`. Current speed is not
used in route cost because no official current threshold was adopted. The route is a PROPOSED route-cost model, not a
safety guarantee; every route carries "Not checked against vessel draft, reefs or official nautical charts."

### GEBCO_2026 land/water grid (added 28 Dec 2026)
- **Source:** official GEBCO_2026 Grid (ice surface elevation version), DOI `10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa`,
  downloaded on 28 Dec 2026 from the CEDA THREDDS NCSS subset service for N 19.5, S 14.5, W 70.5, E 74.5 (exact URL,
  sha256, version `GEBCO_2026 (date_created 2026-04-17)`, attribution and licence are in
  `data/fixtures/gebco/GEBCO_2026_n19.5_s14.5_w70.5_e74.5.metadata.json`).
- **File:** `data/fixtures/gebco/GEBCO_2026_n19.5_s14.5_w70.5_e74.5.nc`, 2,353,590 bytes, sha256
  `5dc9f9c8b3dc617435b2c0c82efe9e35406b039148e9a26508de48d2b39efa52`; 1201 lat x 961 lon x 15 arc-sec (`elevation`
  int16, -3527..1436 m).
- **Use and limit:** Gate F blocks any cell where elevation >= 0 m (exact 0 and NaN/non-finite blocked). This is only a
  land/water mask; it is not a coastline survey, depth model or draft check. The grid's own warning says it should not be
  used for navigation or any purpose relating to safety at sea; ORCA copies that warning into route limitations and
  evidence. City gazetteer points (e.g. Mumbai, Ratnagiri) are on land in GEBCO and honestly return
  `insufficient_data`; route tests use verified offshore sea points.

## PFZ data use (W3, Gate E Option A approved 28 Dec 2026)
`compute_pfz` does not read SST/chlorophyll or produce cells: INCOIS publishes no official numeric suitability method
for ORCA's coarse inputs, and Gate E chose Option A (no invented index). Every valid request returns
`status: insufficient_data` with an empty FeatureCollection and points to the official INCOIS PFZ advisory page
(`https://incois.gov.in/MarineFisheries/PfzAdvisory`). Research sources are in `docs/agent_reports/W3.md` and
`docs/references.md`.

## Official warnings

### NDMA SACHET CAP feed (connected 7 Dec 2026)
Source: NDMA SACHET CAP alert feed (`sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml`), which republishes alerts from
IMD, INCOIS and state authorities. `scripts/refresh_data.py --only warnings` downloads new alerts every 30 min (only ones it
has not seen) into `data/processed/warnings/alerts.json`.
- **Terms of use (checked 26 Dec 2026, `https://sachet.ndma.gov.in/WebsitePolicy`):** the "1.Copyright policy" heading has
  no text on the page; the hyperlinking policy allows linking directly to content hosted on the site (no prior permission,
  no framing); no explicit licence for copying or redistributing alert text was found. ORCA reads the public feed, keeps
  only the alert fields it shows, and links every warning to its original SACHET URL. Reuse terms are still unconfirmed
  and were raised with the user on 26 Dec 2026.
- **14 Dec 2026 snapshot** (`data/fixtures/warnings/alerts.json`, fetched `2026-12-14T13:24:09+05:30`): 80 alerts, of which
  **0** matched the Maharashtra-Goa coast keywords (`region_terms`); severity mix Minor 6, Moderate 52, Severe 22; senders
  were state SDMAs and IMD stations, events mostly fog, fire and avalanche alerts outside our region. It is a frozen fixture
  (`is_fixture: true`, freshness `unknown`), so it cannot on its own confirm "no warnings".
- An alert is shown if it is `Actual`, not cancelled, active at the requested time, and its area, headline or description
  names a place from `REGION_KEYWORDS` (Maharashtra, Konkan, Goa, Mumbai, Thane, Palghar, Raigad, Ratnagiri, Sindhudurg,
  Arabian Sea, west coast). Matching is by text, not by map polygon, so a broad Arabian Sea alert can be shown for a
  point it does not strictly cover (over-inclusion is the safe side).
- "No warnings" is only claimed when the downloaded list is under 12 h old (fixtures excepted) AND the feed's newest item is
  under 7 days old. Otherwise `get_weather_hazards` says warnings could not be confirmed and returns status `partial`.
- Severity map: Minor=advisory, Moderate=watch, Severe=warning, Extreme=severe_warning.
- IMD's own CAP feed (`cap-sources.s3.amazonaws.com/in-imd-en/rss.xml`) had no items and was last built 27 Sep 2026, so it
  is not used.
- **Feed hardening (T6):** the feed address may return the HTML listing page instead of RSS (links are still extracted); an
  alert URL returning HTML/non-CAP, a malformed CAP item, or an item with no expiry/sent time is skipped without inventing
  an alert; an empty feed yields 0 items and no crash; the refresh writes the JSON file atomically. Tests are in
  `backend/tests/unit/connectors/test_sachet.py`.
- Warnings are returned even when the weather values are missing.

### IMD fishermen warning bulletin (curated, T6, 26 Dec 2026)
The IMD Mumbai five-day fishermen warning for the Maharashtra-Goa coast is a PDF, not CAP.
- **Priority endpoint (checked first, 26 Dec 2026 15:02 IST):** `https://mausam.imd.gov.in/mumbai/mcdata/fisherman.pdf`
  returned HTTP 200 (1,117,493 bytes, server Last-Modified 9 Sep 2026), but its text is the **9 September 2026** bulletin
  (valid 09-13 Sep 2026), stale by more than three months, so it is not used for current warnings.
- **Current official bulletin used:** RSMC New Delhi archive PDF issued **Friday 25 December 2026, 2100 HRS IST**, valid
  **25-29 December 2026**: `https://rsmcnewdelhi.imd.gov.in/uploads/archive/45/45_2eefe22d3089f40a3877.pdf` (retrieved
  26 Dec 2026 15:03 IST). The extracted text of both PDFs is stored in `backend/tests/data/imd_fisherman_2026-12-25.txt`
  and `backend/tests/data/imd_fisherman_2026-09-09_mausam.txt`.
- **What the 25 Dec bulletin says:** North Maharashtra coast (up to 75 km) Nil; South Maharashtra-Goa coast (up to 75 km)
  Nil; INCOIS High Wave / Swell Surge warnings (North Maharashtra, South Maharashtra, Goa, Gujarat/Diu/Daman) Nil; Port
  warnings (North Maharashtra, South Maharashtra-Goa) Nil; high-sea (beyond 75 km) squally wind 45-55 kmph gusting to
  65 kmph along and off Somalia, Oman and Pakistan coasts and over SW/WC/NW Arabian Sea & WEIO on Days 1-5, with
  "Fishermen are advised not to venture into these areas during above mentioned period."; next bulletin 0530 IST 26 Dec 2026.
- **Curation:** `data/fixtures/warnings/curated.json` holds one alert per day for that high-sea warning, each with
  `source: "IMD Mumbai fishermen warning bulletin"`, `source_url`, `retrieved_at`, `verified_by: "manual from official PDF"`,
  and all times in `+05:30`. The bulletin has no CAP severity field. Curation rule (also inside the file): coastal,
  high-wave or port `Nil` produces no alert; the high-sea warning above is mapped to Moderate -> ORCA `watch` (shown as
  context, and `watch` never raises the risk level); a future warning naming the Maharashtra/Goa coast would map to
  Severe/Extreme -> `warning`/`severe_warning` (Gate A precedence).
- **Reader:** `backend/app/connectors/sachet_connector.py` merges curated alerts with SACHET alerts under the same rules
  (status `Actual`, `Cancel` references drop the target, active window, region text match). Curated alerts come first,
  carry `is_fixture: true` and confidence `medium`, and have their own evidence object (`source_id: "imd"`); SACHET results
  are never hidden. A missing or malformed curated file is skipped with a limitation, never read as "no warnings"; alerts
  outside the bulletin's five-day window are not claimed. The curated copy is frozen like every other fixture, so any
  later demo period needs a fresh official bulletin (P5).

## Automation and cache
In Docker, `refresh-data` (every 6 h) and `refresh-warnings` (every 30 min) run forever and keep `data/processed/` current;
a failed download keeps the old file. Redis (optional, `REDIS_URL`) caches tool results for 10 min; the cache key contains
the data files' modification times, so a refresh invalidates it at once, and a Redis outage never breaks a question.

## Geofence zones (data/geofences/zones.geojson)
Built by `scripts/build_zones.py` from official source coordinates in `data/geofences/sources/` and verified by
`scripts/verify_zones.py` (see `data/geofences/README.md`). The file contains 128 zones (Gate D decisions approved by the
user on 26 Dec 2026; W1 applied 27 Dec 2026):
- **Malvan approximate box** (`mh_malvan_marine_sanctuary_approx`, `verified:false`): kept unchanged until an official
  boundary file arrives.
- **Goa 2022 no-fishing Areas A, B, C** (`ga_no_fishing_area_a_2022`, `..._b_2022`, `..._c_2022`, `verified:true`,
  `restricted`): the 3 official 4-point polygons from Order `DF/ENF/FSHNG-ZNE-NOTI/2022` dated 12 Dec 2022, Gazette
  Series I No. 37 dated 15 Dec 2022, pp. 1191-1192. Order prints degrees + decimal minutes (0.01'; datum not stated,
  stored WGS-84 per README rule 4); straight lines between vertices; permanent/immediate, all fishing vessels including
  anchoring; no season. Source: https://fisheries.goa.gov.in/wp-content/uploads/2026/02/No-fishing-Zone-dated-15-12-2022.pdf
  (mirror https://www.goa.gov.in/wp-content/uploads/2024/08/No-fishing-Zone-dated-15-12-2022.pdf).
- **Offshore platform designated areas** (124 derived 500 m geodesic circles, `moe_platform_500m_<row>_<slug>`,
  `verified:false`, `restricted`): Gate D2 Option B approved by the user. S.O. 135(E) dated 13 Jan 2009 as amended by
  S.O. 2565(E) dated 12 Jun 2025 (Table A, 172 WGS-84 points; 124 inside `REGION_BBOX`, 46 north of 19.5 N, 2 east
  coast; row 86 seconds fixed as 19'', row 170 malformed and outside region) gives a legal designated distance of up to
  500 m around each installation/structure/platform, not official polygons. Each circle is a derived 48-vertex geodesic
  buffer around the official point (0.5 km radius, area 0.29% under the ideal circle), with `applies_to` disclosing the
  derivation, the para 3 exceptions (cable/pipeline repair, installation services/inspection/transport, navigation
  safety, saving life/property) and that the list may be incomplete because the 2009 original Table (1-247, Shore Datum
  Everest 1830, OCR unusable) is not represented. Source: https://egazette.gov.in/WriteReadData/2025/263760.pdf.
  Limitations: para 3 exceptions are not modelled as exemptions; the circle is a spherical geodesic buffer, not the
  official surveyed boundary; a point on the boundary counts as inside (safe side).
An unmatched geofence result must never be read as "all clear" - only as "no listed zone contains this point".

Other sources checked on 7/26 Dec 2026 and NOT added (no usable official geometry; full table in `docs/agent_reports/T7.md`):
- West coast monsoon fishing ban: 1 June to 31 July every year (61 days). The Centre bans fishing beyond 12 nautical miles
  (traditional non-motorised boats exempt) and the states ban mechanised/motorised boats inside 12 nm for the same period.
  Maharashtra has extended its own ban in some years, so dates must be entered per year with their order as the source.
  No official 12 nm/EEZ geometry in hand, so no seasonal zone is added (dates documented only).
- Malvan Marine Sanctuary (Sindhudurg): notified 13 Apr 1987, 29.122 km2 (core 3.182, buffer 25.94). The coordinates in the
  1987 gazette schedule do not reproduce those areas, so an official boundary file is still needed before it is used.

T7 research details (26 Dec 2026; candidate table in `docs/agent_reports/T7.md`):
- **Goa no-fishing Areas A, B, C**: Order `DF/ENF/FSHNG-ZNE-NOTI/2022` dated
  12 Dec 2022, Official Gazette Series I No. 37 dated 15 Dec 2022 (pp. 1191-1192), made under s.4(1) of the Goa Marine
  Fishing Regulation Act, 1980 and superseding Order `ENF/FSH/15` dated 28-03-2002. Prohibits fishing by any means and by
  any fishing vessel including anchoring in Areas A/B/C (each a 4-point, 0.30' x 0.30' polygon marked by four buoys),
  immediate effect, no expiry. Added as verified zones (see above). Source:
  https://fisheries.goa.gov.in/wp-content/uploads/2026/02/No-fishing-Zone-dated-15-12-2022.pdf
  (mirror https://www.goa.gov.in/wp-content/uploads/2024/08/No-fishing-Zone-dated-15-12-2022.pdf; listed on
  https://fisheries.goa.gov.in/state-enforcement/).
- **2026 monsoon bans**: Centre (Dept of Fisheries) order dated 16 Mar 2026, File No. j-2103035/1/2026-Fy (E-27594), under
  Rule 14(e) of the Sustainable Harnessing of Fisheries in the EEZ Rules, 2025 - West Coast 1 Jun-31 Jul 2026, Indian EEZ
  beyond territorial waters, traditional non-motorised exempt; Maharashtra Gazette Extraordinary Part 4-B, dated
  30 Jun 2026 (order dated 29 Jun 2026) substitutes "15 August" for "31 July" in clause (3) of the 1983 order
  `FDX-1481/22167/181/12-ADF` (state territorial waters); no Goa 2026 order found on https://fisheries.goa.gov.in/gazettes/
  (only "Monsoon Fishing Ban - 2024" listed). No official 12 nm/EEZ geometry in hand, so no seasonal zone is added.
- **12 nm line / EEZ**: G.S.R. 216(E) dated 2 Apr 2025 and corrigendum G.S.R. 253(E) dated 22 Apr 2025 (UN DOALOS deposit
  M.Z.N.168.2025.LOS, 24 Apr 2025) publish baseline point coordinates only; low-water line, 12 nm line and EEZ boundary
  polygons/shapefiles are not published in a usable form - left out.
- **Offshore platform designated areas**: S.O. 135(E) dated 13 Jan 2009 (original Table, numbered 1-247, Shore Datum Everest
  1830; OCR too garbled to use) as amended by S.O. 2565(E) dated 12 Jun 2025 (adds "including fishing vessels" to the entry/passage prohibition,
  adds Marine and Coastal Police Vessels, adds Table A with 172 WGS-84 points). Designated area = installation/platform
  and up to 500 m around it (para 3 exceptions for cable/pipeline repair, installation services/inspection/transport,
  navigation safety and saving life/property). Official geometry is point coordinates + the 500 m rule, not polygons;
  124 Table A points lie inside REGION_BBOX, 46 are north of 19.5 N and 2 are on the east coast (row 170 is malformed
  in the gazette text). Under approved Gate D2 Option B these 124 points are added as derived 500 m geodesic circles
  flagged `verified:false`, with the derivation, para 3 exceptions and incomplete-list caveat in `applies_to`
  (see `data/geofences/README.md`). Sources: https://urja.dghindia.gov.in/dgh/files/Gazette_2009.pdf and
  https://egazette.gov.in/WriteReadData/2025/263760.pdf.
- **Mumbai port limits**: notifications dated 28 May 1982, 26 Oct 2006 (GSR 672(E)/No. 5221) and 27 Apr 2017 (No. 1170)
  are cited in TAMP/ABMP orders, but no full port-limit coordinate table/polygon was located; legacy mumbaiport.gov.in PDF
  links return an HTML shell. The Port Lighterage Anchorage rectangle 18°55'-18°57'N, 72°37'-72°43.5'E (TAMP orders) is an
  anchorage tariff area, not a port limit or restriction - left out.
- **NHO Notices to Mariners / DG Shipping**: Special Edition 2024 Notice 9 (naval exercise/danger areas, incl. three
  noise-ranging boxes off Goa inside/overlapping the Goa 2022 areas) and Special Notice 4C (examination anchorages) are
  temporary, NAVAREA-warning-activated operational notices, not permanent prohibited zones; DG Shipping MS Notice 11 of
  2017 is a TSS/safety-fairway routing measure. Left out of static zones.
- **Malvan Marine Sanctuary**: WII Final Report May 2023 (TR no/2023/11) Tables 5-7 give corners of proposed reorganized
  complexes (a recommendation to the State Govt, not a notified boundary); the Management Plan 2020-21 to 2029-30 Table 1
  has only the same approximate 5+5 GPS points. Official boundary still missing; the approximate box stays `verified:false`.
