# Data sources (Developer A)

Last verified: 5 Dec 2026. Region: Mumbai to Goa, lon 70.5-74.5, lat 14.5-19.5 (`catalog/source_registry.py`).
All times in ORCA are IST (`+05:30`). Providers publish UTC; `processing/normaliser.py` converts once.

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

## Official warnings (connected 7 Dec)
Source: NDMA SACHET CAP alert feed (`sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml`), which republishes alerts from
IMD, INCOIS and state authorities. `scripts/refresh_data.py --only warnings` downloads new alerts every 30 min (only ones it
has not seen) into `data/processed/warnings/alerts.json`. Terms of use not yet reviewed.
- An alert is shown if it is `Actual`, not cancelled, active at the requested time, and its area, headline or description
  names a place from `REGION_KEYWORDS` (Maharashtra, Konkan, Goa, Mumbai, Thane, Palghar, Raigad, Ratnagiri, Sindhudurg,
  Arabian Sea, west coast). Matching is by text, not by map polygon, so a broad Arabian Sea alert can be shown for a
  point it does not strictly cover (over-inclusion is the safe side).
- "No warnings" is only claimed when the downloaded list is under 12 h old (fixtures excepted) AND the feed's newest item is
  under 7 days old. Otherwise `get_weather_hazards` says warnings could not be confirmed and returns status `partial`.
- Severity map: Minor=advisory, Moderate=watch, Severe=warning, Extreme=severe_warning.
- IMD's own CAP feed (`cap-sources.s3.amazonaws.com/in-imd-en/rss.xml`) had no items and was last built 27 Sep 2026, so it
  is not used. IMD's Maharashtra-Goa fishermen bulletin is a PDF: a curated copy of the official bulletin for the demo
  window is still needed (see the questions in the chat).
- Warnings are returned even when the weather values are missing.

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
