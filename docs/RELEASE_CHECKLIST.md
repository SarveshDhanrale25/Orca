# ORCA Part 1 - Release and Demo Checklist (W5)

Prepared 28 Dec 2026 by Developer A (`mem_a`). Submission 31 Dec 2026.
Demo window: **12-13 Jan 2027**. Branch for review: `mem_a` -> PR base `main`.
Never merge or push to `main` from Developer A's work; wait for review.

This file records (a) what was verified on 28 Dec 2026 against the committed
6-9 Dec 2026 fixtures, (b) the exact user-run steps for the 11 Jan 2027
fixture refresh and the demo modes, and (c) the date-dependent items that must
be re-checked after that refresh.

## 1. Current freeze state

| Item | Value |
|---|---|
| Branch | `mem_a` (base `main` at `cc14695`) |
| W5 base commit before this checklist | `83db2c5` (`docs(scenarios): add W4 scenario coverage and references (W4)`) |
| Backend tests | `481 passed` |
| Scenarios | `18/18 passed` |
| Committed demo clock for Dec fixtures | `DEMO_NOW_IST=2026-12-06T08:00:00+05:30` |
| Committed fixture coverage | Ocean/weather 6-9 Dec 2026 UTC; warning snapshot 14 Dec 2026; curated IMD bulletin 25-29 Dec 2026 |
| Docker host ports | Backend `8010`, frontend `3000` (from the user's local `.env` / port-8010 edits) |

Demo date was confirmed as 12-13 Jan 2027. The committed Dec fixtures remain
the reproducible offline test snapshot for the Part 1 submission; the 11 Jan
refresh below replaces the ocean/weather/warning fixtures with the demo-week
snapshot.

## 2. Verification completed on 28 Dec 2026 (dry run, real outputs)

### 2.1 Clean clone from GitHub

A fresh clone of `mem_a` at `83db2c5` in a temp directory (no local `.env`,
no `data/processed`, no frontend `node_modules`):

| Check | Command | Real result |
|---|---|---|
| Tests | `python -m pytest -q` in `backend/` (using shared `.venv`) | `481 passed in 23.92s` |
| Scenarios | `python scripts/run_scenarios.py` | `18/18 scenarios passed; report: .../evaluation/results/latest.json` |
| Compile | `python -m compileall -q backend\app scripts` | exit 0 |
| Pyflakes | `python -m pyflakes backend\app scripts` | exit 0 (no output) |
| Docs paths | `python scripts/check_docs_paths.py docs\architecture.md docs\data_sources.md docs\references.md data\geofences\README.md docs\agent_reports\W4.md` | `OK: all backticked paths exist (3 runtime-only path(s) skipped).` |
| Frontend install | `npm ci` in `frontend/` | 143 packages installed (3 audit advisories reported by npm, no error) |
| Frontend types | `npx tsc --noEmit` in `frontend/` | exit 0 |
| Frontend build | `npx next build` in `frontend/` | exit 0; 6/6 static pages generated; `/`, `/map`, `/settings` built |

### 2.2 Working repository Docker rebuild

| Check | Command | Real result |
|---|---|---|
| Reset stack | `docker compose down -v` | exit 0; backend, frontend, redis, refresh-data, refresh-warnings removed |
| Rebuild and start | `docker compose up --build -d` | exit 0; all five containers built/started |
| Backend health | `Invoke-RestMethod http://localhost:8010/health` | `status: ok`, container `Up (healthy)` on `0.0.0.0:8010->8000/tcp` |
| Frontend | `Invoke-WebRequest http://localhost:3000` | HTTP 200 |
| Compose config | `docker compose config --quiet` | exit 0 |

### 2.3 Real `/query` responses with committed fixtures

Because the repo's local `data/processed` cache is generated at real time, the
fixture dry run stopped `refresh-data` and `refresh-warnings`, moved the
28 Dec processed cache aside (runtime cache is git-ignored), restarted the
backend, and flushed Redis. With the demo clock 6 Dec 08:00 IST, "tomorrow
6 AM" is 7 Dec 06:00 IST. All four queries returned HTTP 200:

| Query | Real result |
|---|---|
| `Marine conditions near Mumbai tomorrow 6 AM` | Answer: `Near Mumbai at 07 Dec 2026, 06:00 IST (6 AM IST): waves 0.3 m, period 3.9 s; swell 0.3 m; current 0.01 m/s; sea surface temperature 27.4 C; chlorophyll 0.23 mg/m3; wind 6.2 km/h (3.3 knots); visibility 11.6 km; rain 0.0 mm/h.` 0 warnings, 5 evidence items all `is_fixture=true`, 6 caveats. |
| `What is the risk near Mumbai tomorrow 6 AM?` | Risk envelope `status: ok`, `risk_level: low`, `risk_score: 0.0`, label `Proposed risk model - requires validation`; evidence Open-Meteo + NDMA SACHET (both fixtures); 0 warnings. |
| `Route from Mumbai to Goa tomorrow 6 AM` | Chat route layer `status: insufficient_data`, `path: null`, reason `Route could not be computed: The start point is on land or unknown elevation (GEBCO elevation >= 0 m).`, disclaimer `Computed route is not a guaranteed safe route.`, 3 limitations including `Not checked against vessel draft, reefs or official nautical charts.` |
| `What is the PFZ near Mumbai tomorrow 6 AM?` | PFZ layer `status: insufficient_data`, reason `PFZ is not available: no official method applies to the available data. Use the official INCOIS PFZ advisories at https://incois.gov.in/MarineFisheries/PfzAdvisory.`, `cells` = empty FeatureCollection (0 features), confidence `low`, disclaimer `Habitat suitability indication, not a guarantee of fish presence.` |

`route-mumbai-goa-offshore` (direct tool scenario, offshore coordinates) also
passed inside the 18/18 suite: a drawn LineString route, contract-valid, zero
land/zone crossings.

### 2.4 Open UI check (browser, real frontend build)

Checked in the OpenCode in-app Chromium browser against the Docker stack:

- `http://localhost:3000`: chat accepted conditions, risk, route and PFZ
  queries; answers rendered with `DEMO DATA`, confidence, evidence panels and
  caveats. Risk query showed `Risk: low` and `Risk models are proposed,
  requires validation.`
- Route query showed the map-layer toggle `Hide Route (not a guaranteed safe
  route)` and the Route overlay `Route is not a guaranteed safe route.` (the
  honest `insufficient_data` path is not drawn).
- PFZ query showed `Hide PFZ suitability (suitability, not guarantee of fish
  presence)` and the PFZ overlay with confidence `low`.
- `http://localhost:3000/map`: MapLibre map loaded, marker placed at Mumbai;
  route overlay text and toggle present.
- Warning banner check: with the demo clock temporarily empty (live date
  28 Dec 2026) and `DATA_MODE=fixtures`, the real curated IMD bulletin alert
  active on 29 Dec produced `Official warnings` above the answer:
  `IMD: High-sea squally wind 45-55 kmph gusting 65 kmph (Day 5, 29-Dec-2026) (watch) - issued 2026-12-29T00:00:00+05:30`.
  With the 6 Dec demo clock there are 0 active warnings, so no banner appears
  in the normal offline demo run.
- Observed B/frontend limitation (not changed by A): the MapLibre base style
  is fetched from `https://demotiles.maplibre.org/style.json`, so map tiles
  need internet. With internet off the chat, evidence and overlays still work
  but the base map is blank. See section 7.

### 2.5 Drills

| Drill | Method | Real result |
|---|---|---|
| Internet off | `docker run --rm -d --network none --env-file .env -e DATA_MODE=fixtures -e DEMO_NOW_IST=2026-12-06T08:00:00+05:30 -e USE_MOCKS=false -v <repo>/data:/app/data orca-backend ...`; queried `127.0.0.1:8000` from inside that container (no network at all; Redis also unreachable) | `/health` 200 `ok`; all four queries HTTP 200 with the expected statuses (conditions data, risk `ok`/`low`, route `insufficient_data`, PFZ `insufficient_data`). |
| Redis off | `docker compose stop redis`; ran the four queries against `http://localhost:8010/query`; then `docker compose start redis` | All four HTTP 200 with the same statuses; no request depended on Redis. |

Both drills passed. Repeat both after the 11 Jan refresh (section 4.6).

### 2.6 Secrets and working tree

- Secrets scan over `git ls-files --cached --others --exclude-standard`
  (Groq/AWS/private-key patterns and non-empty env assignments): `GREP: no
  matches`, `env files: none`. Local untracked `.env` was excluded from the
  scan and is expected to contain only the user's own local settings.
- The user's five uncommitted files (`.env.example`, `README.md`,
  `docker-compose.yml`, `docs/api_guide.md`, `docs/demo_script.md`) were not
  edited or staged by Developer A. Proposed diffs are in
  `docs/agent_reports/W4.md`.

## 3. Cache-precedence pitfall (found during W5)

`DATA_MODE=auto` prefers `data/processed/<source>` per source over
`data/fixtures/` whenever the processed file exists, even if that processed
file does not cover the requested demo time. On 28 Dec the Docker refresh
jobs created `data/processed/open_meteo/grid.json` covering 28 Dec-1 Jan while
the local demo clock was 6 Dec; Open-Meteo then returned no value for 7 Dec
and the risk query degraded to `partial` (or refused). The waves/physics
sources correctly fell back to fixtures because `data/processed/copernicus`
was empty.

Rules for rehearsals and the demo:

- **Offline fixture mode (`DEMO_NOW_IST` set):** use `DATA_MODE=fixtures`, or
  empty `data/processed` and stop `refresh-data` / `refresh-warnings`
  containers. Restart `backend` after changing fixture files (connectors keep
  the parsed grid in memory) and flush Redis (`docker compose exec redis redis-cli FLUSHALL`).
- **Live mode (demo week):** leave `DEMO_NOW_IST` empty and use
  `DATA_MODE=auto` with `refresh-data` and `refresh-warnings` running, so the
  fresh processed cache is preferred.
- **Offline backup on demo week:** if `data/processed` contains 11 Jan fresh
  data covering 12 Jan, `auto` is fine; if using the committed fixtures
  instead, use `DATA_MODE=fixtures` (or clear `data/processed`).

## 4. Demo-data timeline and checklist

### 4.1 9 Jan 2027 (user, 3 days before demo)

- [ ] Confirm Docker Desktop is running and ports `8010`/`3000` are free.
- [ ] Confirm Copernicus Marine credentials work in your own shell (never
      write credentials into the repo or `.env`):
  ```powershell
  cd "C:\VS CODE\Orca"
  $env:COPERNICUSMARINE_SERVICE_USERNAME="<your username>"
  $env:COPERNICUSMARINE_SERVICE_PASSWORD="<your password>"
  .venv\Scripts\python.exe scripts\refresh_data.py --only copernicus --start 2027-01-11 --days 4
  ```
  Expected: three `[copernicus] ...` blocks for `waves`, `physics`,
  `chlorophyll`, exit code 0. This only downloads into `data/fixtures/copernicus/`
  when run with `--target fixtures`; without `--target fixtures` it writes the
  runtime `data/processed` cache (also acceptable as a login smoke test, but
  remove the runtime cache afterwards if you want fixture-clock rehearsals).
- [ ] Check the scheduled refresh jobs once the stack is up:
  `docker compose logs --tail=40 refresh-data refresh-warnings`.
  Expected: `[warnings] ...` line and `[open-meteo] wrote ...`; `refresh-data`
  should no longer print Copernicus credential failures.
- [ ] Check official sources still respond: INCOIS PFZ advisory URL
      (`https://incois.gov.in/MarineFisheries/PfzAdvisory`), SACHET RSS feed
      (`https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml`),
      Open-Meteo API. Record any outage and fall back to fixtures.

### 4.2 11 Jan 2027 - refresh demo fixtures (user, own shell)

Run on 11 Jan (not earlier: the Open-Meteo request uses `forecast_days=days+1`,
which starts from the actual run day). `--start` is a UTC date; `--days 4`
covers 11-15 Jan 2027 UTC (0:00 on 15 Jan), which includes 12-13 Jan IST.

```powershell
cd "C:\VS CODE\Orca"
$env:COPERNICUSMARINE_SERVICE_USERNAME="<your username>"
$env:COPERNICUSMARINE_SERVICE_PASSWORD="<your password>"
.venv\Scripts\python.exe scripts\refresh_data.py --target fixtures --start 2027-01-11 --days 4
Write-Output "refresh_exit=$LASTEXITCODE"
```

Expected output (values differ by data): `[warnings] <n> in feed, <n> kept,
newest sent ...`, three `[copernicus] ...` blocks, `[open-meteo] wrote
...data\fixtures\open_meteo\grid.json`, and `refresh_exit=0`. If Copernicus
fails mid-way the old file is kept (exit non-zero) - do not proceed to freeze
with a partial refresh.

Verify the refreshed fixture coverage (prints only dates/counts, no secrets):

```powershell
@'
import json
from pathlib import Path
import xarray as xr

for name in ("waves_mumbai_goa.nc", "physics_mumbai_goa.nc", "chl_mumbai_goa.nc"):
    p = Path("data/fixtures/copernicus") / name
    ds = xr.open_dataset(p)
    t = ds["time"].values
    print(name, "time", str(t[0]), "->", str(t[-1]), "steps", len(t))
    ds.close()
om = json.loads(Path("data/fixtures/open_meteo/grid.json").read_text(encoding="utf-8"))
times = om["points"][0]["hourly"]["time"]
print("open_meteo points", len(om["points"]), "time", times[0], "->", times[-1], "fetched", om.get("fetched_at_utc"))
alerts = json.loads(Path("data/fixtures/warnings/alerts.json").read_text(encoding="utf-8"))
print("sachet alerts", len(alerts.get("alerts", [])), "fetched", alerts.get("fetched_at_ist"), "items_seen", alerts.get("items_seen"))
print("curated bulletin kept:", Path("data/fixtures/warnings/curated.json").exists())
'@ | .venv\Scripts\python.exe -
```

Expected: Copernicus times are 2027-01-11 -> 2027-01-14/15, Open-Meteo times
start 2027-01-11 and end 2027-01-15, SACHET fetched 11 Jan 2027, curated file
still present. If any file failed, fix the cause (credentials/network) and
rerun; never hand-edit fixture numbers.

Freeze the refreshed fixtures on `mem_a` (never `main` directly; no secrets):

```powershell
git status --short
git add data/fixtures/copernicus data/fixtures/open_meteo data/fixtures/warnings/alerts.json
git diff --cached --stat
git commit -m "chore(data): refresh demo fixtures for 12-13 Jan (W5)"
git push origin mem_a
```

### 4.3 Post-refresh updates required (date-dependent constants)

The following files hard-code the 6-9 Dec / 7 Dec 2026 fixture window and are
expected to need date/expectation updates after the 11 Jan refresh. Update
them from the **actual verified new data**; never weaken honesty checks or
delete tests. If the refreshed data shows a warning or a different risk level,
keep the stricter honest assertion (warning shown first, no safety guarantee).

| File | What to update after refresh |
|---|---|
| `scripts/run_scenarios.py` | `DEFAULT_DEMO_NOW` (currently `2026-12-06T08:00:00+05:30`) to a clock inside the refreshed fixtures (e.g. `2027-01-11T08:00:00+05:30`), or always pass `--now`. |
| `evaluation/scenarios.yaml` | `route-mumbai-goa-offshore` `args.time` (currently `2026-12-07T06:00:00+05:30`) to a time inside the refreshed fixtures (e.g. `2027-01-12T06:00:00+05:30`); re-check `risk_status`, `risk_level`, `warnings_active` for the `risk`/`warnings` chat cases against the actual refreshed data. Keep route/PFZ honesty checks. |
| `backend/tests/unit/tools/test_route_tool.py` | The real-fixture `real_fixtures` tests use `WHEN` from `backend/tests/conftest.py` (`2026-12-06T11:30:00+05:30`), which is outside the refreshed data; use a time inside the refreshed fixtures for these real-fixture route tests (synthetic tests can keep Dec dates). |
| `backend/tests/unit/connectors/test_sachet.py` | `test_fixture_snapshot_has_80_alerts_and_none_for_our_coast` asserts the 14 Dec snapshot (80 alerts, fetched `2026-12-14T13:24:09+05:30`); update it to assert the new snapshot's structural/real values (do not just delete it; keep proving the real snapshot shape and no false coastal matches unless the refresh genuinely contains one). |
| `docs/data_sources.md` | Update the fixture snapshot date/coverage paragraph ("80 alerts fetched 14 Dec", "6-9 Dec") to the refreshed values. |
| `docs/RELEASE_CHECKLIST.md` / `docs/agent_reports/W5.md` | Record the refreshed coverage and new gate outputs. |

Nothing in `data/fixtures/gebco/`, `data/fixtures/warnings/curated.json`,
`data/geofences/`, risk rules or contracts changes with the refresh.

### 4.4 Full gate after refresh

Run from the repo root (with the refreshed fixtures and `.env` demo clock set
inside them, or pass `--now`):

```powershell
cd "C:\VS CODE\Orca\backend"
..\.venv\Scripts\python.exe -m pytest -q
cd "C:\VS CODE\Orca"
.venv\Scripts\python.exe scripts\run_scenarios.py --now 2027-01-11T08:00:00+05:30
.venv\Scripts\python.exe -m compileall -q backend\app scripts
.venv\Scripts\python.exe -m pyflakes backend\app scripts
.venv\Scripts\python.exe scripts\check_docs_paths.py docs\agent_reports\W5.md docs\architecture.md docs\data_sources.md docs\references.md docs\RELEASE_CHECKLIST.md data\geofences\README.md
docker compose config --quiet
docker compose build backend
```

Expected: 0 failed tests (count >= 481 unless date-specific tests are updated
as above), 18/18 scenarios (or more if added), exit 0 for compile/pyflakes/docs/
compose config/build. Then repeat section 2.1 clean-clone and section 2.2
`docker compose down -v` + `up --build` checks, section 2.3 real `/query`
checks, and section 2.5 drills.

### 4.5 Demo modes on 12-13 Jan 2027

**Live (recommended if internet and credentials work):**

- `.env`: `DEMO_NOW_IST=` (empty), `DATA_MODE=auto`.
- `docker compose up --build -d`; confirm `/health`, `docker compose logs
  --tail=30 refresh-data refresh-warnings`, and that a demo query returns
  `DEMO DATA` absent (live) and current timestamps.
- Run the demo script queries. PFZ stays an honest `insufficient_data`
  response with the INCOIS link; city-to-city chat route stays honest
  `insufficient_data` because the city gazetteer points are on land.

**Offline backup (no internet needed for API/chat):**

- `.env`: `DEMO_NOW_IST=2027-01-12T08:00:00+05:30`, `DATA_MODE=fixtures`.
- Stop `refresh-data` and `refresh-warnings` (or do not start them) so they
  cannot overwrite fixtures; clear `data/processed` runtime cache if present;
  restart `backend`; flush Redis.
- `docker compose up -d backend redis frontend`; queries show `DEMO DATA`
  badges. Confirm answers with the 12 Jan clock (e.g. "tomorrow 6 AM" = 13 Jan
  06:00 IST).
- Internet-off limitations: chat/API/warnings/evidence work; the MapLibre
  base map style is remote (`https://demotiles.maplibre.org/style.json`), so
  the map background is blank offline unless B's frontend is changed to a
  bundled style or tiles were already cached. Keep a screen recording backup.

### 4.6 Offline and Redis-off drills to repeat on demo week

Offline container check (no network; fixtures mode):

```powershell
cd "C:\VS CODE\Orca"
$mount = (Join-Path (Get-Location).Path "data") + ":/app/data"
docker rm -f orca-offline-drill 2>$null | Out-Null
docker run --rm -d --name orca-offline-drill --network none --env-file .env -e DATA_MODE=fixtures -e DEMO_NOW_IST=2027-01-12T08:00:00+05:30 -e USE_MOCKS=false -v $mount orca-backend uvicorn app.main:app --host 0.0.0.0 --port 8000
Start-Sleep -Seconds 4
@'
import json, urllib.request
base = "http://127.0.0.1:8000"
for q in ["Marine conditions near Mumbai tomorrow 6 AM", "What is the risk near Mumbai tomorrow 6 AM?",
          "Route from Mumbai to Goa tomorrow 6 AM", "What is the PFZ near Mumbai tomorrow 6 AM?"]:
    req = urllib.request.Request(base + "/query", data=json.dumps({"query": q, "language": "en"}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode())
    layers = {l.get("type"): l.get("data", {}) for l in d.get("map_layers", []) if l.get("type") in ("route", "pfz")}
    print(r.status, q, "| warnings", len(d.get("warnings", [])), "| risk", (d.get("risk") or {}).get("status"),
          "| route", layers.get("route", {}).get("status"), "| pfz", layers.get("pfz", {}).get("status"))
'@ | docker exec -i orca-offline-drill python -
docker rm -f orca-offline-drill | Out-Null
```

Expected: four `200` lines with warnings/risk/route/PFZ statuses appropriate to
the refreshed data; route remains `insufficient_data` for city coordinates;
PFZ stays `insufficient_data`.

Redis-off check on the compose stack:

```powershell
docker compose stop redis
# run the same four /query requests against http://localhost:8010/query
docker compose start redis
```

Expected: all four HTTP 200 with the same statuses; no exception when Redis is
down.

## 5. Clean-clone and PR commands (for the user, after W5 commit)

```powershell
cd "C:\VS CODE\Orca"
git status --short
git log --oneline -5
git push origin mem_a

$clone = "$env:TEMP\orca_clean_check"
if (Test-Path $clone) { Remove-Item -Recurse -Force $clone }
git clone --branch mem_a --single-branch https://github.com/SarveshDhanrale25/Orca.git $clone
cd "$clone\backend"
C:\VS\CODE\Orca\.venv\Scripts\python.exe -m pytest -q
cd $clone
C:\VS\CODE\Orca\.venv\Scripts\python.exe scripts\run_scenarios.py
cd "$clone\frontend"
npm ci
npx tsc --noEmit
npx next build
```

Expected last lines: `481 passed` (or higher), `18/18 scenarios passed`,
`tsc_exit=0`, `next_build_exit=0`.

### PR title / description (for `mem_a` -> `main`)

**Title:** `Part 1: risk, quality gate, route, PFZ, geofences, scenarios and release checklist`

**Description:**

- Part 1 implementation on `mem_a`: risk engine with approved WMO/IMD bands
  and warning precedence; quality gate (freshness/coverage/conflict/provenance/
  uncertainty) wired in Gate B; distance engine; official geofence zones (128
  features, 3 verified Goa polygons, 1 approximate Malvan box, 124 derived
  platform circles; `verified:false` disclosed); official IMD bulletin
  curation; GEBCO-based A* route engine and `compute_route` under Gate F;
  honest `compute_pfz` `insufficient_data` response under Gate E Option A;
  scenario suite 18/18; docs (`architecture`, `data_sources`, `references`,
  `RELEASE_CHECKLIST`, agent reports).
- Gates: `481 passed`, `18/18` scenarios, `compileall`/`pyflakes` clean,
  `scripts/check_docs_paths.py` clean, secrets scan clean, Docker compose
  config/build and health on 8010, frontend `tsc`/`next build` clean, offline
  and Redis-off drills passed (28 Dec 2026 dry run).
- Honesty limits: PFZ says not available with official INCOIS URL; routes are
  not checked against vessel draft/reefs/nautical charts and city gazetteer
  points on land return `insufficient_data`; missing warning terms/zone
  geometry gaps disclosed.
- Pending user/hand-off: 11 Jan 2027 fixture refresh (credentials in user's
  shell), post-refresh date-constant update and full gate rerun; optional W6
  PostGIS only after freeze and explicit approval.

Commands (run after review approval; do not merge from Developer A):

```powershell
gh pr create --base main --head mem_a --title "Part 1: risk, quality gate, route, PFZ, geofences, scenarios and release checklist" --body-file docs\agent_reports\W5.md
# or open https://github.com/SarveshDhanrale25/Orca/compare/main...mem_a
```

(Use a short body manually if `docs/agent_reports/W5.md` is long; the
description above is the intended PR body.)

## 6. Hand-off and ownership notes

- Developer A owns data layer, risk/PFZ/route/geofence tools and quality gate;
  Developer B owns supervisor/assembler/narrator/frontend. A did not edit B's
  files in W4/W5.
- Open B-side proposals awaiting approval: show `check_geofence` result in
  chat; show PFZ/route `reason` and limitations text in chat; consider a
  bundled/offline MapLibre style for the offline demo.
- City gazetteer coordinates (Mumbai `18.94,72.83`; Ratnagiri `16.99,73.30`)
  are land in GEBCO_2026, so chat routes starting there return
  `insufficient_data`; use offshore points for the drawn-route scenario
  (`route-mumbai-goa-offshore`) or approve a gazetteer/UI coordinate change.
- W6 PostGIS remains blocked until after freeze and explicit user approval; it
  is the cut candidate if time is short.

## 7. Known limits to state honestly in the demo

- PFZ is **not available** in ORCA Part 1: no official INCOIS method for the
  available coarse inputs; the tool returns `insufficient_data`, empty cells
  and the official INCOIS advisory link. An empty PFZ is not "no fish".
- Route is a PROPOSED cost over GEBCO land mask, approved risk points,
  active official zones and official warnings at the start point; it is not
  checked against vessel draft, reefs or official nautical charts, has no
  official edge-hazard convention, and no smoothing.
- Geofences include approximate/derived zones (`verified:false`) and omit
  official geometry not available (monsoon-ban sea areas, 12 nm/EEZ line,
  Mumbai port limits, NHO areas, TSS, official Malvan boundary).
- Warning area matching is by place-name text; SACHET reuse terms still have
  an open non-blocking ask.
- MapLibre base style is remote, so the base map is blank with internet off.
- Offline fixture demo uses `DEMO DATA` badges and is not live data; the
  committed Dec fixtures remain the reproducible test snapshot until the
  11 Jan refresh is committed.
