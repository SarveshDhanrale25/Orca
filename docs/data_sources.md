# Data sources (Developer A)

Last verified: 5 Dec 2026 (official warnings/bulletin re-checked 26 Dec 2026). Region: Mumbai to Goa, lon 70.5-74.5, lat 14.5-19.5 (`backend/app/catalog/source_registry.py`).
All times in ORCA are IST (`+05:30`). Providers publish UTC; `backend/app/processing/normaliser.py` converts once.

## How data reaches the app
`scripts/refresh_data.py` downloads the region into `data/processed/` (live cache, git-ignored). Tools read from disk,
never from the internet (a Copernicus call takes about 6 s). If no cache exists, `data/fixtures/` (a frozen copy of the
same format) is used and every evidence object says `is_fixture: true`. `DATA_MODE=auto|live|fixtures` controls this.

## Sources in use
| Source | What we take | Dataset (verified 5 Dec) | Step / resolution | Licence |
|---|---|---|---|---|
| Copernicus Marine | waves | `cmems_mod_glo_wav_anfc_0.083deg_PT3H-i` | 3 h, ~9 km | free, credit CMEMS |
| Copernicus Marine | currents, temperature (0.49 m) | `cmems_mod_glo_phy_anfc_0.083deg_PT1H-m` | 1 h, ~9 km | free, credit CMEMS |
| Copernicus Marine | chlorophyll | `cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m` | daily mean, ~28 km | free, credit CMEMS |
| Open-Meteo | wind, gusts, rain, visibility | forecast API, 0.25 deg grid of points | 1 h | CC BY 4.0, **non-commercial only** |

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
Curated by hand, one official source per zone (see `data/geofences/README.md`). The file starts empty on purpose: until a
zone is added, the geofence tools answer `insufficient_data` and say that an empty result is not an all-clear.
Checked on 7 Dec 2026:
- West coast monsoon fishing ban: 1 June to 31 July every year (61 days). The Centre bans fishing beyond 12 nautical miles
  (traditional non-motorised boats exempt) and the states ban mechanised/motorised boats inside 12 nm for the same period.
  Maharashtra has extended its own ban in some years, so dates must be entered per year with their order as the source.
- Malvan Marine Sanctuary (Sindhudurg): notified 13 Apr 1987, 29.122 km2 (core 3.182, buffer 25.94). The coordinates in the
  1987 gazette schedule do not reproduce those areas, so an official boundary file is needed before it is used.
