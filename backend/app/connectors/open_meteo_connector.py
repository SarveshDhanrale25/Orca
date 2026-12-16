"""Open-Meteo: wind, gusts, rain and visibility from a prefetched 0.25 degree grid (grid.json).
Licence: CC BY 4.0, free for NON-COMMERCIAL use. The UI must show 'Weather data by Open-Meteo.com'."""
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.catalog.source_registry import SOURCES
from app.config import settings
from app.connectors.base_connector import build_evidence
from app.processing.normaliser import clean, ist_iso, metres_to_km, to_ist, utc_from_naive_iso
from app.processing.point_extractor import haversine_km, nearest_time

_CACHE: dict = {}


@dataclass
class WeatherSample:
    values: dict = field(default_factory=dict)      # contract name -> float | None
    evidence: dict | None = None
    notes: list = field(default_factory=list)
    available: bool = False


def _load(path: Path) -> dict:
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CACHE:
        raw = json.loads(path.read_text(encoding="utf-8"))
        pts = raw["points"]
        _CACHE[key] = {
            "fetched_at": to_ist(utc_from_naive_iso(raw["fetched_at_utc"].rstrip("Z"))),
            "lats": np.array([p["latitude"] for p in pts]),
            "lons": np.array([p["longitude"] for p in pts]),
            "points": pts,
            "times": [[utc_from_naive_iso(t) for t in p["hourly"]["time"]] for p in pts],
        }
    return _CACHE[key]


class OpenMeteoConnector:
    def locate(self) -> tuple[Path, bool] | None:
        cache = settings.data_dir / "processed" / "open_meteo" / "grid.json"
        fixture = settings.data_dir / "fixtures" / "open_meteo" / "grid.json"
        if settings.data_mode in ("auto", "live") and cache.exists():
            return cache, False
        if settings.data_mode in ("auto", "fixtures") and fixture.exists():
            return fixture, True
        return None

    def sample(self, lat: float, lon: float, target_ist, now=None) -> WeatherSample:
        out = WeatherSample()
        found = self.locate()
        if found is None:
            out.notes.append("No weather data file is available (run scripts/refresh_data.py).")
            return out
        path, is_fixture = found
        g = _load(path)
        dist = haversine_km(lat, lon, g["lats"], g["lons"])
        i = int(np.argmin(dist))
        if dist[i] > settings.open_meteo_max_km:
            out.notes.append(f"No weather grid point within {settings.open_meteo_max_km:.0f} km (outside the data area).")
            return out
        hit = nearest_time(g["times"][i], target_ist, 35)
        if hit is None:
            t = g["times"][i]
            out.notes.append(f"Weather data covers {ist_iso(t[0])} to {ist_iso(t[-1])}, not the requested time.")
            return out
        t_idx, offset_min = hit
        h = g["points"][i]["hourly"]

        def at(name):
            seq = h.get(name)
            return None if seq is None else seq[t_idx]

        vis = at("visibility")
        out.values = {
            "wind_speed_ms": clean(at("wind_speed_10m")),
            "wind_gust_ms": clean(at("wind_gusts_10m")),
            "wind_direction_deg": clean(at("wind_direction_10m")),
            "rain_rate_mm_h": clean(at("precipitation")),          # mm over the preceding hour = mm/h
            "visibility_km": None if vis is None else clean(metres_to_km(vis)),
        }
        plat, plon = float(g["lats"][i]), float(g["lons"][i])
        out.evidence = build_evidence(
            ev_id=f"ev_openmeteo_{to_ist(g['times'][i][t_idx]):%Y%m%d%H%M}", source_id="open_meteo",
            dataset_id="open-meteo forecast API (best_match model mix)", url=SOURCES["open_meteo"]["url"],
            data_kind="forecast", variables=list(out.values.keys()), lat=plat, lon=plon,
            valid_at=to_ist(g["times"][i][t_idx]), fetched_at=g["fetched_at"], resolution_km=25.0,
            is_fixture=is_fixture, snapped_km=float(dist[i]), snapped=False, time_offset_min=offset_min,
            step_min=60, now=now,
            reason=("Open-Meteo hourly model forecast at the grid point "
                    f"{float(dist[i]):.1f} km from the requested point; the underlying model is not named per point."))
        out.available = True
        return out
