"""Synthetic file builders for route tool tests (W2).

These write the same on-disk shapes as the real fixtures: a GEBCO_2026
NetCDF subset (lat/lon/elevation + metadata sidecar), zones.geojson,
Copernicus waves NetCDF and Open-Meteo grid.json. Tests can then exercise
the full tool (validation, evidence, statuses) without touching data/.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import xarray as xr

from app.catalog.source_registry import GEBCO_FIXTURE_FILE
from app.fixture_clock import fixture_iso, fixture_start_utc

IST = timezone(timedelta(hours=5, minutes=30))
T0 = fixture_start_utc()


def make_gebco(dirpath: Path, lats: np.ndarray, lons: np.ndarray, elevation: np.ndarray,
               metadata: dict | None = None) -> Path:
    """Write data/fixtures/gebco/<GEBCO file>.nc + metadata sidecar."""
    out = dirpath / "fixtures" / "gebco"
    out.mkdir(parents=True, exist_ok=True)
    path = out / GEBCO_FIXTURE_FILE
    ds = xr.Dataset(
        {
            "elevation": (("lat", "lon"), np.asarray(elevation, dtype="int16"),
                          {"long_name": "Elevation", "units": "m"}),
        },
        coords={
            "lat": ("lat", np.asarray(lats, dtype="float64"),
                    {"units": "degrees_north", "long_name": "latitude"}),
            "lon": ("lon", np.asarray(lons, dtype="float64"),
                    {"units": "degrees_east", "long_name": "longitude"}),
        },
        attrs={
            "title": "GEBCO_2026 Grid (synthetic test subset)",
            "creator": "GEBCO through the Nippon Foundation-GEBCO Seabed 2030 Project",
            "license": "public domain",
            "comment": "The data in this synthetic test grid must not be used for navigation.",
        },
    )
    ds.to_netcdf(path, engine="h5netcdf")
    meta = {
        "dataset": "GEBCO_2026 Grid (synthetic test subset)",
        "version": "GEBCO_2026 (test)",
        "doi": "10.5285/test-only",
        "attribution": "GEBCO through the Nippon Foundation-GEBCO Seabed 2030 Project",
        "warning": "The data in this test grid must not be used for navigation.",
        "license": "public domain",
        "source_url": "https://www.gebco.net/",
        "retrieved_at_ist": fixture_iso(0, 0),
    }
    if metadata:
        meta.update(metadata)
    (out / (path.stem + ".metadata.json")).write_text(json.dumps(meta), encoding="utf-8")
    return path


def make_zones(dirpath: Path, features: list[dict]) -> Path:
    """Write data/geofences/zones.geojson with the given feature dicts."""
    out = dirpath / "geofences"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "zones.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return path


def zone_feature(zone_id: str, name: str, lon_min: float, lat_min: float,
                 lon_max: float, lat_max: float, *, verified: bool = True,
                 season: dict | None = None, zone_type: str = "restricted",
                 applies_to: str | None = None) -> dict:
    props = {
        "zone_id": zone_id,
        "name": name,
        "zone_type": zone_type,
        "authority": "Test authority",
        "source_url": "https://example.invalid/test-zone",
        "verified": verified,
    }
    if season is not None:
        props["season"] = season
    if applies_to is not None:
        props["applies_to"] = applies_to
    return {
        "type": "Feature",
        "properties": props,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [lon_min, lat_min], [lon_max, lat_min],
                [lon_max, lat_max], [lon_min, lat_max], [lon_min, lat_min],
            ]],
        },
    }


def circle_zone_feature(zone_id: str, name: str, lon: float, lat: float,
                        radius_deg: float, **kwargs) -> dict:
    pts = []
    for k in range(16):
        ang = 2.0 * np.pi * k / 16.0
        pts.append([lon + radius_deg * np.cos(ang), lat + radius_deg * np.sin(ang)])
    pts.append(pts[0])
    props = {
        "zone_id": zone_id,
        "name": name,
        "zone_type": kwargs.get("zone_type", "restricted"),
        "authority": "Test authority",
        "source_url": "https://example.invalid/test-zone",
        "verified": kwargs.get("verified", False),
        "applies_to": "all vessels (test)",
    }
    if kwargs.get("season") is not None:
        props["season"] = kwargs["season"]
    return {"type": "Feature", "properties": props,
            "geometry": {"type": "Polygon", "coordinates": [pts]}}


def make_waves(dirpath: Path, lats: np.ndarray, lons: np.ndarray, times: list[datetime],
               wave_m: np.ndarray) -> Path:
    """Write a Copernicus-shaped waves NetCDF (time, latitude, longitude)."""
    out = dirpath / "fixtures" / "copernicus"
    out.mkdir(parents=True, exist_ok=True)
    t = np.array([np.datetime64(x.replace(tzinfo=None)) for x in times])
    wave_m = np.asarray(wave_m, dtype="float64")
    shape = (len(t), len(lats), len(lons))
    if wave_m.shape != shape:
        raise ValueError(f"wave_m must have shape {shape}, got {wave_m.shape}")
    ds = xr.Dataset(
        {
            "VHM0": (("time", "latitude", "longitude"), wave_m, {"units": "m"}),
            "VTPK": (("time", "latitude", "longitude"), np.where(np.isfinite(wave_m), 8.0, np.nan),
                     {"units": "s"}),
            "VMDR": (("time", "latitude", "longitude"), np.where(np.isfinite(wave_m), 225.0, np.nan),
                     {"units": "degree"}),
            "VHM0_SW1": (("time", "latitude", "longitude"), np.where(np.isfinite(wave_m), 0.5, np.nan),
                         {"units": "m"}),
        },
        coords={
            "time": t,
            "latitude": np.asarray(lats, dtype="float64"),
            "longitude": np.asarray(lons, dtype="float64"),
        },
    )
    path = out / "waves_mumbai_goa.nc"
    ds.to_netcdf(path, engine="h5netcdf")
    return path


def make_wind(dirpath: Path, lats: np.ndarray, lons: np.ndarray, times: list[datetime],
              wind_ms: float | np.ndarray = 5.0, *,
              fetched_at_utc: str | None = None) -> Path:
    """Write an Open-Meteo-shaped grid.json at the given point grid."""
    out = dirpath / "fixtures" / "open_meteo"
    out.mkdir(parents=True, exist_ok=True)
    if fetched_at_utc is None:
        fetched_at_utc = (T0 - timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%S")
    time_labels = [x.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M") for x in times]
    lats = np.asarray(lats, dtype="float64")
    lons = np.asarray(lons, dtype="float64")
    if np.ndim(wind_ms) == 0:
        wind_grid = np.full((lats.size, lons.size), float(wind_ms))
    else:
        wind_grid = np.asarray(wind_ms, dtype="float64")
        assert wind_grid.shape == (lats.size, lons.size)
    pts = []
    for i, la in enumerate(lats):
        for j, lo in enumerate(lons):
            w = np.round(wind_grid[i, j], 4)
            pts.append({
                "latitude": float(la),
                "longitude": float(lo),
                "hourly": {
                    "time": time_labels,
                    "wind_speed_10m": [float(w)] * len(time_labels),
                    "wind_gusts_10m": [float(w) + 2.0] * len(time_labels),
                    "wind_direction_10m": [270.0] * len(time_labels),
                    "precipitation": [0.0] * len(time_labels),
                    "visibility": [10000.0] * len(time_labels),
                },
            })
    path = out / "grid.json"
    path.write_text(json.dumps({"fetched_at_utc": fetched_at_utc, "points": pts}), encoding="utf-8")
    return path


def full_route_dataset(dirpath: Path, *, n: int = 41,
                       wave_m: float = 0.8, wind_ms: float = 5.0,
                       alerts: list | None = None, newest: str | None = None,
                       zone_features: list[dict] | None = None,
                       land_box: tuple | None = None) -> dict:
    """Create a complete synthetic fixture set over the Mumbai-Goa region.

    Grid: 0.125 deg over lat 14.5..19.5, lon 70.5..74.5 (covers both gazetteer
    city points Mumbai 18.94,72.83 and Goa 15.30,73.90). All cells are water
    unless `land_box=(lon_min, lat_min, lon_max, lat_max)` marks land.
    """
    lats = np.round(np.linspace(14.5, 19.5, n), 4)
    lons = np.round(np.linspace(70.5, 74.5, n), 4)
    elev = np.full((n, n), -20, dtype="int16")
    if land_box is not None:
        lo0, la0, lo1, la1 = land_box
        land = ((lats[:, None] >= la0) & (lats[:, None] <= la1) &
                (lons[None, :] >= lo0) & (lons[None, :] <= lo1))
        elev[land] = 20
    make_gebco(dirpath, lats, lons, elev)
    zones = zone_features if zone_features is not None else [
        zone_feature("test_zone_far", "Far test zone", 70.55, 14.55, 70.60, 14.60, verified=False),
    ]
    make_zones(dirpath, zones)
    times = [T0 + timedelta(hours=3 * i) for i in range(25)]
    wave = np.full((len(times), n, n), wave_m, dtype="float64")
    make_waves(dirpath, lats, lons, times, wave)
    wtimes = [T0 + timedelta(hours=i) for i in range(48)]
    make_wind(dirpath, lats, lons, wtimes, wind_ms)
    if alerts is not None:
        out = dirpath / "fixtures" / "warnings"
        out.mkdir(parents=True, exist_ok=True)
        payload = {
            "fetched_at_ist": fixture_iso(0, 10),
            "feed_url": "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml",
            "items_seen": len(alerts),
            "newest_alert_sent": newest,
            "alerts": alerts,
        }
        (out / "alerts.json").write_text(json.dumps(payload), encoding="utf-8")
    return {"lats": lats, "lons": lons, "elevation": elev}
