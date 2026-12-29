# ORCA Part 1 - Release and Demo Checklist (W5, updated C5 29 Dec 2026)

Prepared 28 Dec 2026 by Developer A (`mem_a`); updated 29 Dec 2026 after
user-approved C1-C3 and re-verified for C5. Submission 31 Dec 2026.
Demo window: **12-13 Jan 2027**. Branch for review: `mem_a` -> PR base `main`.
Never merge or push to `main` from Developer A's work; wait for review.

This file records (a) what was verified on 29 Dec 2026 against the committed
6-9 Dec 2026 fixtures, (b) the exact user-run steps for the 11 Jan 2027
fixture refresh and the demo modes, and (c) the date-dependent items that must
be re-checked after that refresh.

## 1. Current freeze state

| Item | Value |
|---|---|
| Branch | `mem_a` (base `main` at `cc14695`) |
| Post-W5 changes | C1 endpoint snap, C2 visible route/PFZ reason + limitations, C3 offline map fallback, C4 one fixture-clock manifest, C5 this re-verification |
| Backend tests | `496 passed` (C5 real run; baseline at W5 was 481) |
| Scenarios | `18/18 passed` |
| Committed demo clock | `DEMO_NOW_IST=2026-12-06T08:00:00+05:30` (derived from `evaluation/fixture_clock.yaml`; see C4) |
| Committed fixture coverage | Ocean/weather 6-9 Dec 2026 UTC; warning snapshot 14 Dec 2026 (80 alerts); curated IMD bulletin 25-29 Dec 2026; GEBCO_2026 15 arc-sec subset 14.502-19.502 N / 70.502-74.502 E |
| Docker host ports | Backend `8010`, frontend `3000` (from the user's local `.env` / port-8010 edits) |

Approved post-W5 changes now in `mem_a`:

| Change | Summary |
|---|---|
| C1 | Route endpoints on land move at most 15 km to the nearest GEBCO sea cell outside every loaded zone; original point, moved point, distance and `"not an official harbour or departure point"` are stated in `reason` and `limitations`; no sea cell within 15 km stays `insufficient_data`. Full land/zone/warning/disclaimer checks still run. |
| C2 | B's response assembler adds the exact route/PFZ `reason` and all tool `limitations` to chat `caveats`; official warnings remain the separate first block. |
| C3 | B's `MapView` uses the remote MapLibre demo style when it loads; on remote style error or a 4 s timeout it switches to a plain local background style with no sources or third-party map data. Markers and route/PFZ/geofence overlay cards stay visible, and the map pane stays viewport-height (`h-screen`, sticky on desktop). Online behaviour is unchanged. |
| C4 | `evaluation/fixture_clock.yaml` + `backend/app/fixture_clock.py` are the single source for fixture/scenario/test clocks and SACHET snapshot metadata; the 11 Jan refresh edits one manifest instead of scattered date constants. |

Demo date was confirmed as 12-13 Jan 2027. The committed Dec fixtures remain
the reproducible offline test snapshot for the Part 1 submission; the 11 Jan
refresh below replaces the ocean/weather/warning fixtures with the demo-week
snapshot.

## 2. Verification completed on 29 Dec 2026 (C5 final run, real outputs)

### 2.1 Clean clone from GitHub

The W5 clean clone on 28 Dec 2026 at `83db2c5` passed `481 passed`, `18/18`
scenarios, `compileall`/`pyflakes` exit 0, docs paths clean, `npm ci` (143
packages; 3 audit advisories reported by npm, no error), `npx tsc --noEmit`
exit 0 and `npx next build` exit 0 with 6/6 static pages.

The C5 clean clone on 29 Dec 2026 of `mem_a` at `f9985f7` (no local `.env`,
`data/processed` only `.gitkeep`, fresh `node_modules`; a docs-only follow-up
commit records this evidence, with no code/fixture/frontend change) passed:
`496 passed in 31.61s`, `18/18 scenarios passed`, `compileall`/`pyflakes` exit
0, docs paths OK, secrets scan clean (`env files: none`; `GREP: no matches`),
`docker compose config --quiet` and `docker compose build backend` exit 0,
`npm ci` added 143 packages (3 audit advisories reported by npm, no error),
`npx tsc --noEmit` exit 0 and `npx next build` exit 0 with 6/6 static pages.
Full outputs are in `docs/agent_reports/C5.md`.

### 2.2 Working repository Docker rebuild (C5, 29 Dec 2026)

| Check | Command | Real result |
|---|---|---|
| Reset stack | `docker compose down -v` | exit 0; backend, frontend, redis, refresh-data, refresh-warnings removed; network removed |
| Rebuild and start | `docker compose up --build -d` | exit 0; backend, refresh-data, refresh-warnings and frontend images built; all five containers created and started |
| Backend health | `Invoke-RestMethod http://localhost:8010/health` | `{"status":"ok","has_answer":false,"data_freshness":{}}`; container `Up (healthy)` on `0.0.0.0:8010->8000/tcp` |
| Frontend | `Invoke-WebRequest http://localhost:3000` | HTTP 200; frontend image built Next.js with 6/6 static pages |
| Compose config | `docker compose config --quiet` | exit 0 |

### 2.3 Real `/query` responses with committed fixtures (C5)

Because the repo's local `data/processed` cache is generated at real time, the
fixture run stopped `refresh-data` and `refresh-warnings`, cleared
`data/processed` runtime cache, restarted the backend, and flushed Redis. With
the 6 Dec demo clock (`DEMO_NOW_IST=2026-12-06T08:00:00+05:30`), "tomorrow
6 AM" is 7 Dec 06:00 IST. All four queries returned HTTP 200:

| Query | Real result (29 Dec 2026, built Docker stack) |
|---|---|
| `Marine conditions near Mumbai tomorrow 6 AM` | 200, 0.71 s. Answer: `Near Mumbai at 07 Dec 2026, 06:00 IST (6 AM IST): waves 0.3 m, period 3.9 s; swell 0.3 m; current 0.01 m/s; sea surface temperature 27.4 C; chlorophyll 0.23 mg/m3; wind 6.2 km/h (3.3 knots); visibility 11.6 km; rain 0.0 mm/h.` 0 warnings, 5 evidence items all `is_fixture=true`, 5 caveats. |
| `What is the risk near Mumbai tomorrow 6 AM?` | 200, 0.08 s. Risk envelope `status: ok`, `risk_level: low`, `risk_score: 0.0`; evidence Open-Meteo + NDMA SACHET (both fixtures); 0 warnings, 4 caveats (includes proposed-risk-model caveat). |
| `Route from Mumbai to Goa tomorrow 6 AM` | 200, 1.05 s. Route `status: ok`, `distance_km: 452.9595426844691` (453.0 km / 244.6 nm), 878 path points, 15 caveats. Start on land `(18.9400, 72.8300)` moved to GEBCO sea cell `(18.9354, 72.8146)`, 1.70 km away, with `"not an official harbour or departure point"`. Exact `reason` and all limitations are present in `caveats` (C2). |
| `What is the PFZ near Mumbai tomorrow 6 AM?` | 200, 0.06 s. PFZ `status: insufficient_data`, `confidence: low`, `cells` empty FeatureCollection (0 features), reason `PFZ is not available: no official method applies to the available data. Use the official INCOIS PFZ advisories at https://incois.gov.in/MarineFisheries/PfzAdvisory.` 9 caveats; exact reason + limitations visible in chat (C2). |

The `route-mumbai-goa` and `route-mumbai-goa-offshore` scenarios (and unit
tests) also assert contract validity and zero land/active-zone crossings;
`route-mumbai-goa-offshore` draws the offshore route; city route queries now
return `ok` via C1 disclosure.

### 2.4 UI check (final Docker build, C5)

Checked against the rebuilt Docker stack (`http://localhost:3000/map`) in
headless Chrome via CDP, with the real frontend talking to the real backend:

- Online: `data-map-fallback="false"`, remote MapLibre demo style loaded
  (C3 separately recorded style/tile/font HTTP 200), map canvas 900 px high.
- Route query `Route from Mumbai to Goa tomorrow 6 AM`: map-layer toggle
  `Hide Route (not a guaranteed safe route)`, route overlay
  `Route is not a guaranteed safe route.` with
  `452.9595426844691 km` and C1 snap caveat; overlay inside the viewport
  (y=814..888 of 900), marker 27x41 px visible.
- PFZ query `What is the PFZ near Mumbai tomorrow 6 AM?`: toggle
  `Hide PFZ suitability (suitability, not guarantee of fish presence)`, PFZ
  overlay with the C2 INCOIS reason visible, marker present.
- Network-blocked run (`Network.setBlockedURLs(["*demotiles.maplibre.org*"])`):
  remote style requests failed, `data-map-fallback="true"`, plain local
  background displayed, same route overlay/toggle, marker and PFZ overlay
  remained visible in the viewport; no console errors/warnings.
- Warning banner check from W5: with the curated IMD bulletin active on 29 Dec
  and the live clock, official warnings appear above the answer; with the
  6 Dec demo clock there are 0 active warnings, so no banner appears in the
  normal offline demo run.
- Screenshots and JSON results are outside the repo under
  C:\Users\prabh\AppData\Local\Temp\opencode\c5_verify (not tracked).

### 2.5 Drills (C5 re-run on rebuilt image, 29 Dec 2026)

| Drill | Method | Real result |
|---|---|---|
| Internet off | `docker run --rm -d --network none --env-file .env -e DATA_MODE=fixtures -e DEMO_NOW_IST=2026-12-06T08:00:00+05:30 -e USE_MOCKS=false -e REDIS_URL= -v <repo>/data:/app/data orca-backend uvicorn app.main:app --host 0.0.0.0 --port 8000`; queried from inside the container | All four queries HTTP 200: conditions 200 warnings 0; risk `ok`; route `ok` (C1 snap); PFZ `insufficient_data`. |
| Redis off | `docker compose stop redis`; ran the same four queries against `http://localhost:8010/query`; `docker compose start redis` | All four HTTP 200 with the same statuses; no request depended on Redis. |

Both drills passed; repeat both after the 11 Jan refresh (section 4.6).

### 2.6 Secrets and working tree

- Secrets scan over tracked env files (excluding `.env.example`) and a
  high-signal pattern scan (`sk-...`, `gsk_...`, non-placeholder Copernicus
  password assignment): `env files: none`, `GREP: no matches`. Local untracked
  `.env` was excluded and is expected to contain only the user's own settings;
  no credentials are written into the repo or docs.
- The user's five uncommitted files (`.env.example`, `README.md`,
  `docker-compose.yml`, `docs/api_guide.md`, `docs/demo_script.md`) were not
  edited or staged by Developer A. Proposed diffs are in
  `docs/agent_reports/W4.md`.
- C2/C3 edited B-owned files only under explicit user approval
  (`backend/app/supervisor/response_assembler.py` and
  `frontend/src/components/map/MapView.tsx`); exact diffs are in
  `docs/agent_reports/C2.md` and `docs/agent_reports/C3.md`.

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
  empty `data/processed` (keep `.gitkeep`) and stop `refresh-data` /
  `refresh-warnings` containers. Restart `backend` after changing fixture files
  (connectors keep the parsed grid in memory) and flush Redis
  (`docker compose exec redis redis-cli FLUSHALL`).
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
      write credentials into the repo or `.env`). The password is read masked
      and only exported for this PowerShell session:
  ```powershell
  cd "C:\VS CODE\Orca"
  $u = Read-Host "Copernicus user"; $p = Read-Host "Password" -AsSecureString; $env:COPERNICUSMARINE_SERVICE_USERNAME=$u; $env:COPERNICUSMARINE_SERVICE_PASSWORD=[System.Net.NetworkCredential]::new("",$p).Password
  .venv\Scripts\python.exe scripts\refresh_data.py --only copernicus --start 2027-01-11 --days 4
  ```
  Expected: three `[copernicus] ...` blocks for `waves`, `physics`,
  `chlorophyll`, exit code 0. Without `--target fixtures` this writes the
  runtime `data/processed` cache (also acceptable as a login smoke test, but
  clear runtime cache afterwards if you want fixture-clock rehearsals).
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
$u = Read-Host "Copernicus user"; $p = Read-Host "Password" -AsSecureString; $env:COPERNICUSMARINE_SERVICE_USERNAME=$u; $env:COPERNICUSMARINE_SERVICE_PASSWORD=[System.Net.NetworkCredential]::new("",$p).Password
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

Then update the single clock manifest (C4) from the actual refreshed warning
snapshot, and freeze on `mem_a` (never `main` directly; no secrets):
`evaluation/fixture_clock.yaml` -> `fixture_start_utc` (e.g.
`"2027-01-11T00:00:00Z"`), `snapshot_fetched_at_ist` (from refreshed
`data/fixtures/warnings/alerts.json` `fetched_at_ist`), `snapshot_alert_count`
(from refreshed `data/fixtures/warnings/alerts.json` length).

```powershell
git status --short
git add data/fixtures/copernicus data/fixtures/open_meteo data/fixtures/warnings/alerts.json evaluation/fixture_clock.yaml
git diff --cached --stat
git commit -m "chore(data): refresh demo fixtures for 12-13 Jan (W5)"
git push origin mem_a
```

### 4.3 Post-refresh updates required (date-dependent items)

C4 moved all test/scenario clocks and SACHET snapshot metadata to
`evaluation/fixture_clock.yaml`; no scattered clock edits are needed. Update
the manifest from the **actual verified new data**, then re-check any
expectations that depend on real refreshed values. Never invent numbers,
weaken honesty checks or delete tests; if refreshed data shows a warning or a
different risk level, keep the stricter honest assertion (warnings first, no
safety guarantee).

| File | What to update after refresh |
|---|---|
| `evaluation/fixture_clock.yaml` | The only clock edit: `fixture_start_utc`, `snapshot_fetched_at_ist`, `snapshot_alert_count` from the refreshed fixtures. Tests (`backend/tests/conftest.py`, `backend/tests/route_helpers.py`, connector/tool/integration tests) and scenario demo clock derive from it. |
| `evaluation/scenarios.yaml` | Re-check `risk_status`, `risk_level` and `warnings_active` expectations for the `risk`/`warnings` chat cases against the actual refreshed data; keep route/PFZ honesty checks. `route-mumbai-goa-offshore` time is the clock-relative phrase `"tomorrow 6 AM IST"` resolved from the manifest. |
| `backend/tests/unit/connectors/test_sachet.py` | `test_fixture_snapshot_asserts_manifest_metadata_and_no_coastal_match` asserts the manifest snapshot count/fetched time and no false coastal matches; re-check against the refreshed snapshot (do not delete it; keep proving real snapshot shape and no false coastal matches unless the refresh genuinely contains one). |
| `docs/data_sources.md` | Update the fixture snapshot date/coverage paragraph ("80 alerts fetched 14 Dec", "6-9 Dec") to the refreshed values. |
| `docs/RELEASE_CHECKLIST.md` / `docs/agent_reports/C5.md` | Record the refreshed coverage and new gate outputs. |

Nothing in `data/fixtures/gebco/`, `data/fixtures/warnings/curated.json`,
`data/geofences/`, risk rules or contracts changes with the refresh unless
the official source itself changes (re-curate the bulletin if expired).

### 4.4 Full gate after refresh

Run from the repo root (with `.env` demo clock inside the refreshed fixtures
if using fixture mode):

```powershell
cd "C:\VS CODE\Orca\backend"
..\.venv\Scripts\python.exe -m pytest -q
cd "C:\VS CODE\Orca"
.venv\Scripts\python.exe scripts\run_scenarios.py
.venv\Scripts\python.exe -m compileall -q backend\app scripts
.venv\Scripts\python.exe -m pyflakes backend\app scripts
.venv\Scripts\python.exe scripts\check_docs_paths.py docs\architecture.md docs\data_sources.md docs\references.md docs\agent_reports\C1.md docs\agent_reports\C2.md docs\agent_reports\C3.md docs\agent_reports\C4.md docs\agent_reports\C5.md docs\agent_progress.md data\geofences\README.md
docker compose config --quiet
docker compose build backend
```

Expected: 0 failed tests (count >= 496 unless tests are added), 18/18
scenarios (or more if added), exit 0 for compile/pyflakes/docs/compose
config/build; frontend `npx tsc --noEmit` and `npx next build` if frontend
changed. Then repeat clean-clone, `docker compose down -v` + `up --build`,
real `/query` checks and the two drills for the refreshed snapshot.

### 4.5 Demo modes on 12-13 Jan 2027

**Live (recommended if internet and credentials work):**

- `.env`: `DEMO_NOW_IST=` (empty), `DATA_MODE=auto`.
- `docker compose up --build -d`; confirm `/health`, `docker compose logs
  --tail=30 refresh-data refresh-warnings`, and that demo queries return
  `DEMO DATA` absent (live) and current timestamps.
- Run the demo script queries. PFZ stays an honest `insufficient_data`
  response with the INCOIS link; city-to-city route returns `ok` with on-land
  endpoints snapped within 15 km and disclosed (`"not an official harbour or
  departure point"`), as long as live wave/wind grids cover the requested
  time; if a route input is missing it returns `partial` with the penalty and
  limitation disclosed.

**Offline backup (no internet needed for API/chat):**

- `.env`: `DEMO_NOW_IST=2027-01-12T08:00:00+05:30`, `DATA_MODE=fixtures`.
- Stop `refresh-data` and `refresh-warnings` (or do not start them) so they
  cannot overwrite fixtures; clear `data/processed` runtime cache if present;
  restart `backend`; flush Redis.
- `docker compose up -d backend redis frontend`; queries show `DEMO DATA`
  badges. Confirm answers with the 12 Jan clock (e.g. "tomorrow 6 AM" = 13 Jan
  06:00 IST).
- Offline map behaviour (C3): the remote MapLibre base style fails or times
  out after 4 s and the map switches to a plain local background
  (`#e8f1f5`, no sources/third-party data). Route/PFZ/geofence overlay cards
  and the marker remain visible in the viewport; there are no coastlines or
  tiles offline. Keep a screen recording backup.

### 4.6 Offline and Redis-off drills to repeat on demo week

Offline container check (no network; fixtures mode):

```powershell
cd "C:\VS CODE\Orca"
$mount = (Join-Path (Get-Location).Path "data") + ":/app/data"
docker rm -f orca-offline-drill 2>$null | Out-Null
docker run --rm -d --name orca-offline-drill --network none --env-file .env -e DATA_MODE=fixtures -e DEMO_NOW_IST=2027-01-12T08:00:00+05:30 -e USE_MOCKS=false -e REDIS_URL= -v $mount orca-backend uvicorn app.main:app --host 0.0.0.0 --port 8000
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
the refreshed data; route is `ok` for city coordinates (C1 snap) when the
fixtures cover the requested time; PFZ stays `insufficient_data`. For the
current Dec fixtures use `DEMO_NOW_IST=2026-12-06T08:00:00+05:30` and the
verified result is route `ok`, risk `ok`, PFZ `insufficient_data`.

Redis-off check on the compose stack:

```powershell
docker compose stop redis
# run the same four /query requests against http://localhost:8010/query
docker compose start redis
```

Expected: all four HTTP 200 with the same statuses; no exception when Redis is
down.

## 5. Clean-clone and PR commands (for the user)

```powershell
cd "C:\VS CODE\Orca"
git status --short
git log --oneline -6
git push origin mem_a

$clone = "$env:TEMP\orca_clean_check"
if (Test-Path $clone) { Remove-Item -Recurse -Force $clone }
git clone --branch mem_a --single-branch https://github.com/SarveshDhanrale25/Orca.git $clone
cd "$clone\backend"
C:\VS\CODE\Orca\.venv\Scripts\python.exe -m pytest -q
cd $clone
C:\VS\CODE\Orca\.venv\Scripts\python.exe scripts\run_scenarios.py
C:\VS\CODE\Orca\.venv\Scripts\python.exe scripts\check_docs_paths.py docs\architecture.md docs\data_sources.md docs\references.md docs\RELEASE_CHECKLIST.md docs\agent_reports\C1.md docs\agent_reports\C2.md docs\agent_reports\C3.md docs\agent_reports\C4.md docs\agent_reports\C5.md docs\agent_progress.md data\geofences\README.md
cd "$clone\frontend"
npm ci
npx tsc --noEmit
npx next build
```

Expected last lines: `496 passed` (or higher), `18/18 scenarios passed`,
docs paths OK, `tsc` exit 0, `next build` exit 0 with 6/6 static pages.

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
- Post-W5 approved changes: C1 endpoint snap to nearest GEBCO sea cell
  (<= 15 km, fully disclosed); C2 route/PFZ `reason` and all limitations
  visible in chat while official warnings remain first; C3 offline MapLibre
  fallback to a plain local background with overlays/markers kept visible;
  C4 single fixture-clock manifest `evaluation/fixture_clock.yaml`; C5 full
  re-verification and updated release checklist (masked credential input).
- Gates: `496 passed`, `18/18` scenarios, `compileall`/`pyflakes` clean,
  `scripts/check_docs_paths.py` clean, secrets scan clean, Docker compose
  config/build and health on 8010, frontend `tsc`/`next build` clean, clean
  clone passed, `docker compose down -v` + `up --build` healthy, real
  conditions/risk/route/PFZ `/query` checks, UI online+network-blocked check,
  offline and Redis-off drills passed (29 Dec 2026).
- Honesty limits: PFZ says not available with official INCOIS URL; routes are
  PROPOSED-cost GEBCO land/zone avoidance, not checked against vessel
  draft/reefs/nautical charts, city land endpoints move <= 15 km with
  `"not an official harbour or departure point"`; missing warning terms/zone
  geometry gaps disclosed; offline base map is a plain local background, not
  coastlines/tiles.
- Pending user/hand-off: 11 Jan 2027 fixture refresh (credentials in user's
  masked shell input); edit `evaluation/fixture_clock.yaml`, re-check
  refreshed values, run full gate + clean clone; optional W6 PostGIS only
  after freeze and explicit approval.

Commands (run after review approval; do not merge from Developer A):

```powershell
gh pr create --base main --head mem_a --title "Part 1: risk, quality gate, route, PFZ, geofences, scenarios and release checklist" --body-file docs\agent_reports\W5.md
# or open https://github.com/SarveshDhanrale25/Orca/compare/main...mem_a
```

(Use the description above as the PR body; `gh` is not installed on
Developer A's machine, so open the compare URL or use the web UI.)

## 6. Hand-off and ownership notes

- Developer A owns data layer, risk/PFZ/route/geofence tools and quality gate;
  Developer B owns supervisor/assembler/narrator/frontend. Under explicit user
  approval, C2 edited only `backend/app/supervisor/response_assembler.py` and
  C3 edited only `frontend/src/components/map/MapView.tsx`; exact diffs are in
  `docs/agent_reports/C2.md` and `docs/agent_reports/C3.md`.
- Open B-side proposal awaiting approval: show the `check_geofence` result
  (zone status/reason) visibly in chat. PFZ/route reason+limitations are done
  (C2) and offline map fallback is done (C3).
- City gazetteer points (Mumbai `18.94,72.83`; Ratnagiri `16.99,73.30`) are
  land in GEBCO_2026; since C1 a route endpoint there moves at most 15 km to
  the nearest GEBCO sea cell outside every zone and discloses the original
  point, moved point, distance and `"not an official harbour or departure
  point"`. If no sea cell is within 15 km the route remains `insufficient_data`.
- W6 PostGIS remains blocked until after freeze and explicit user approval; it
  is the cut candidate if time is short.

## 7. Known limits to state honestly in the demo

- PFZ is **not available** in ORCA Part 1: no official INCOIS method for the
  available coarse inputs; the tool returns `insufficient_data`, empty cells
  and the official INCOIS advisory link. An empty PFZ is not "no fish".
- Route is a PROPOSED cost over GEBCO land mask, approved risk points,
  active official zones and official warnings at the start point; it is not
  checked against vessel draft, reefs or official nautical charts, has no
  official edge-hazard convention, and no smoothing. Land endpoints move at
  most 15 km to sea with disclosure and are not official harbours/departure
  points.
- Geofences include approximate/derived zones (`verified:false`) and omit
  official geometry not available (monsoon-ban sea areas, 12 nm/EEZ line,
  Mumbai port limits, NHO areas, TSS, official Malvan boundary).
- Warning area matching is by place-name text; SACHET reuse terms still have
  an open non-blocking ask.
- Online the map uses the remote MapLibre demo style. If that style fails to
  load (offline demo, C3), MapView falls back to a plain local background with
  no sources or third-party data; route/PFZ/geofence cards and the marker stay
  visible, but coastlines/tiles are absent offline.
- Route/PFZ `reason` and all tool limitations are shown verbatim in chat
  caveats (C2), so the route caveat list is long by design; official warnings
  remain the separate first block.
- Offline fixture demo uses `DEMO DATA` badges and is not live data; the
  committed Dec fixtures remain the reproducible test snapshot until the
  11 Jan refresh is committed.
