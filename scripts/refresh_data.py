"""Prefetch the Mumbai-Goa region so the app never waits for a remote call.

  python scripts/refresh_data.py --target processed          # live cache (run every ~6 h)
  python scripts/refresh_data.py --target fixtures --days 4  # frozen demo snapshot (commit it at the freeze)
  python scripts/refresh_data.py --only warnings             # just the official warnings (run every ~30 min)

Needs COPERNICUSMARINE_SERVICE_USERNAME / _PASSWORD in the environment (never in the repo).
Downloads go to a temp name first and replace the real file only when complete."""
import argparse
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.catalog.source_registry import (COPERNICUS_DATASETS, OPEN_METEO_GRID_STEP_DEG,  # noqa: E402
                                         OPEN_METEO_HOURLY, REGION_BBOX, SACHET_FEED_URL, SURFACE_DEPTH_M)
from app.connectors.sachet_connector import extract_alert_urls, parse_cap  # noqa: E402


def cmems_command(key: str, start: str, end: str, out_dir: Path, out_name: str) -> list[str]:
    """Same flags as the verified manual commands (Dec 5)."""
    spec = COPERNICUS_DATASETS[key]
    lon0, lat0, lon1, lat1 = REGION_BBOX
    cmd = ["copernicusmarine", "subset", "--dataset-id", spec.dataset_id]
    for v in spec.variables:
        cmd += ["-v", v]
    cmd += ["--minimum-longitude", str(lon0), "--maximum-longitude", str(lon1),
            "--minimum-latitude", str(lat0), "--maximum-latitude", str(lat1)]
    if key == "physics":
        cmd += ["--minimum-depth", str(SURFACE_DEPTH_M), "--maximum-depth", str(SURFACE_DEPTH_M)]
    elif key == "chlorophyll":
        cmd += ["--minimum-depth", "0", "--maximum-depth", "1"]
    cmd += ["--start-datetime", start, "--end-datetime", end,
            "--output-directory", str(out_dir), "--output-filename", out_name]
    return cmd


def open_meteo_grid() -> list[tuple[float, float]]:
    lon0, lat0, lon1, lat1 = REGION_BBOX
    n_lat = int(round((lat1 - lat0) / OPEN_METEO_GRID_STEP_DEG)) + 1
    n_lon = int(round((lon1 - lon0) / OPEN_METEO_GRID_STEP_DEG)) + 1
    return [(round(lat0 + i * OPEN_METEO_GRID_STEP_DEG, 4), round(lon0 + j * OPEN_METEO_GRID_STEP_DEG, 4))
            for i in range(n_lat) for j in range(n_lon)]


def open_meteo_urls(points: list[tuple[float, float]], days: int, chunk: int = 50) -> list[str]:
    urls = []
    for k in range(0, len(points), chunk):
        part = points[k:k + chunk]
        urls.append("https://api.open-meteo.com/v1/forecast?"
                    f"latitude={','.join(str(p[0]) for p in part)}&longitude={','.join(str(p[1]) for p in part)}"
                    f"&hourly={','.join(OPEN_METEO_HOURLY)}&wind_speed_unit=ms&cell_selection=sea"
                    f"&forecast_days={days}")
    return urls


def merge_open_meteo(responses: list) -> dict:
    """A request with several coordinates returns a list; with one it returns an object."""
    points = []
    for r in responses:
        points.extend(r if isinstance(r, list) else [r])
    return {"fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
            "points": [{"latitude": p["latitude"], "longitude": p["longitude"], "hourly": p["hourly"]}
                       for p in points]}


def update_warnings(existing: dict | None, feed_text: str, fetch, now: datetime, max_new: int = 80) -> dict:
    """Incremental: only alerts we have not downloaded yet are fetched (polite to the government server).
    `fetch(url) -> xml text` is injected so this can be tested offline. Alerts expired for over 7 days are dropped."""
    old = (existing or {}).get("alerts", [])
    known = {a.get("source_url") for a in old}
    urls = extract_alert_urls(feed_text)
    new = []
    for url in [u for u in urls if u not in known][:max_new]:
        try:
            alert = parse_cap(fetch(url), url)
        except Exception:                      # one broken alert must not stop the others
            continue
        if alert:
            new.append(alert)
    keep = [a for a in old + new if datetime.fromisoformat(a["expires"]) > now - timedelta(days=7)]
    newest = max((a["sent"] for a in keep), default=None)
    return {"fetched_at_ist": now.astimezone(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds"),
            "feed_url": SACHET_FEED_URL, "items_seen": len(urls), "newest_alert_sent": newest, "alerts": keep}


def _http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ORCA-demo/0.1 (research prototype)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def refresh_warnings(out_dir: Path) -> bool:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "alerts.json"
    existing = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
    try:
        data = update_warnings(existing, _http_get(SACHET_FEED_URL), _http_get, datetime.now(timezone.utc))
    except Exception as ex:
        print(f"  FAILED: warnings ({type(ex).__name__}: {ex}) (old file kept)")
        return False
    tmp = out_dir / "alerts.json.tmp"
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, target)
    print(f"[warnings] {data['items_seen']} in feed, {len(data['alerts'])} kept, newest sent {data['newest_alert_sent']}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["processed", "fixtures"], default="processed")
    ap.add_argument("--days", type=int, default=4)
    ap.add_argument("--start", help="UTC date YYYY-MM-DD (default: today)")
    ap.add_argument("--only", choices=["all", "copernicus", "openmeteo", "warnings"], default="all")
    args = ap.parse_args()

    start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc) if args.start else \
        datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=args.days)
    s, e = start.strftime("%Y-%m-%dT%H:%M:%S"), end.strftime("%Y-%m-%dT%H:%M:%S")

    base = ROOT / "data" / args.target
    cm_dir, om_dir = base / "copernicus", base / "open_meteo"
    cm_dir.mkdir(parents=True, exist_ok=True)
    om_dir.mkdir(parents=True, exist_ok=True)
    failures = 0

    if args.only in ("all", "warnings"):
        failures += 0 if refresh_warnings(base / "warnings") else 1
    for key, spec in (COPERNICUS_DATASETS.items() if args.only in ("all", "copernicus") else []):
        tmp = f"{spec.file_name}.tmp.nc"
        (cm_dir / tmp).unlink(missing_ok=True)
        print(f"[copernicus] {key} {s} -> {e}")
        res = subprocess.run(cmems_command(key, s, e, cm_dir, tmp), env=os.environ)
        if res.returncode == 0 and (cm_dir / tmp).exists():
            os.replace(cm_dir / tmp, cm_dir / spec.file_name)       # atomic swap, old file stays if we fail
        else:
            failures += 1
            print(f"  FAILED: {key} (old file kept)")

    if args.only not in ("all", "openmeteo"):
        return 1 if failures else 0
    try:
        responses = []
        for url in open_meteo_urls(open_meteo_grid(), args.days + 1):
            with urllib.request.urlopen(url, timeout=60) as r:
                responses.append(json.loads(r.read().decode("utf-8")))
        tmp = om_dir / "grid.json.tmp"
        tmp.write_text(json.dumps(merge_open_meteo(responses)), encoding="utf-8")
        os.replace(tmp, om_dir / "grid.json")
        print(f"[open-meteo] wrote {om_dir / 'grid.json'}")
    except Exception as ex:
        failures += 1
        print(f"  FAILED: open-meteo ({type(ex).__name__}: {ex}) (old file kept)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
