"""The public `compute_route` tool (W2: deterministic A* under the Gate F policy).

What it is
    A contract-safe wrapper around the pure `app.engines.route_astar` engine.
    It validates the `start` / `end` / `time` arguments B registers, loads the
    frozen GEBCO_2026 land/water grid and the official geofence zones, samples
    wave height and wind speed on the route grid, checks official warnings and
    returns a `RouteOutput` envelope.

Why it exists
    Gate F (approved by the user on 28 Dec 2026) fixes ORCA's route policy:
    - block land where GEBCO elevation >= 0 m (no invented safe depth/draft);
    - exclude all active official zones;
    - use ONLY the approved risk YAML points for wave/wind cost penalties:
      `cost = distance_km` base, `wave_penalty = distance_km * wave_points/100`,
      wind points into `hazard_penalty` the same way, `current_penalty = 0`;
    - missing wave/wind = no penalty + `status: partial` + disclosed;
    - land/zone-blocked start/end or unreachable = `insufficient_data`;
    - C1 (approved 29 Dec 2026): a route endpoint on land may move to the
      nearest GEBCO sea cell outside every zone, at most 15 km away; the
      original point, moved point and distance are stated in `reason` and
      `limitations`, and the moved point is labelled "not an official harbour
      or departure point"; if no sea cell exists within 15 km the route stays
      `insufficient_data`;
    - every route carries "Not checked against vessel draft, reefs or official
      nautical charts." and the contract disclaimer;
    - severe wave/wind path cells or an active official warning for the area
      are stated FIRST in `reason` and `limitations`;
    - the final path is re-checked against land and all active zones.

Who calls it
    backend/app/llm/tool_registry.py -> B's planner/orchestrator with the
    registered argument names `start`, `end`, `time` (kept unchanged).

What it must never do
    Raise to the caller; invent thresholds, depths, safe routes or data;
    silently drop missing inputs; or let a low cost make a dangerous route
    look safe.
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np

from app.catalog.source_registry import (
    COPERNICUS_DATASETS,
    OPEN_METEO_GRID_STEP_DEG,
    SNAP_RESOLUTION_FACTOR,
    SOURCES,
)
from app.config import settings
from app.connectors.base_connector import build_evidence, file_fetched_at
from app.connectors.gebco_connector import GebcoConnector
from app.connectors.open_meteo_connector import OpenMeteoConnector, _load as load_open_meteo_grid
from app.connectors.sachet_connector import SachetConnector
from app.engines.distance_engine import DEGREE_KM
from app.engines.geofence_engine import load_zones, split_by_time
from app.engines.route_astar import (
    ENDPOINT_SNAP_MAX_KM,
    plan_route,
    severe_points,
    snap_land_endpoint,
)
from app.processing.netcdf_reader import field_at, load_nc, sha256_of, times_utc
from app.processing.normaliser import ist_iso, parse_ist, to_ist
from app.processing.point_extractor import haversine_km, nearest_time
from app.tools.common import envelope, log
from app.tools.risk import load_rules

# Contract constants (contracts/schemas/engine_io.schema.json#/$defs/RouteOutput).
DISCLAIMER = "Computed route is not a guaranteed safe route."
# Gate F (28 Dec 2026): every route must say what was NOT checked.
DRAFT_NOTE = "Not checked against vessel draft, reefs or official nautical charts."

_ZONES_FILE = "geofences/zones.geojson"
_ZERO_COST = {
    "distance": 0.0,
    "wave_penalty": 0.0,
    "current_penalty": 0.0,
    "hazard_penalty": 0.0,
    "total": 0.0,
}
_WARNINGS_NOT_CHECKED = (
    "Official IMD/INCOIS warnings could not be confirmed, so an empty warning list "
    "does not mean there are none."
)
# Mirrors app/tools/weather.py and the SACHET connector: warning feed is matched
# by place-name text, never by a mapped alert polygon.
_WARNINGS_TEXT_ONLY = (
    "Official warning areas are matched by place-name text, not by a mapped warning polygon."
)
# Open-Meteo licence requires this credit in user-facing output
# (data/fixtures/open_meteo grid + docs/data_sources.md).
_OPEN_METEO_CREDIT = "Weather data by Open-Meteo.com"

# Cached geometric mapping from GEBCO cells to the nearest Open-Meteo point.
_WIND_INDEX_CACHE: dict = {}
# Bump-safe cache limit: keep at most 8 synthetic/real mapping grids in memory.
_WIND_INDEX_CACHE_LIMIT = 8


# --------------------------------------------------------------------------
# Input validation (mirrors app/tools/pfz.py: reject bad input as error)
# --------------------------------------------------------------------------

def _parse_location(value, label: str) -> tuple[tuple[float, float] | None, str | None]:
    """Validate one RouteInput Location object -> ((lat, lon), None) or (None, error)."""
    if not isinstance(value, dict):
        return None, f"Invalid input: {label} must be an object with lat and lon."
    extra = sorted(set(value) - {"lat", "lon"})
    if extra:
        return None, f"Invalid input: {label} has unknown field(s): {', '.join(extra)}."
    if "lat" not in value or "lon" not in value:
        return None, f"Invalid input: {label} requires both lat and lon."
    out = []
    for key, lo, hi in (("lat", -90.0, 90.0), ("lon", -180.0, 180.0)):
        raw = value[key]
        # bool is an int subclass in Python; reject it explicitly like PFZ.
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None, f"Invalid input: {label}.{key} must be a finite number."
        number = float(raw)
        if not math.isfinite(number):
            return None, f"Invalid input: {label}.{key} must be a finite number."
        if not (lo <= number <= hi):
            return None, f"Invalid input: {label}.{key} is outside [{lo:g}, {hi:g}]."
        out.append(number)
    return (out[0], out[1]), None


def _base_fields() -> dict:
    return {
        "path": None,
        "distance_km": None,
        "distance_nm": None,
        "cost_breakdown": dict(_ZERO_COST),
        "hazards_avoided": [],
        "disclaimer": DISCLAIMER,
    }


def _error(inputs: dict, reason: str, limitations: list[str] | None = None,
           evidence: list[dict] | None = None) -> dict:
    limits = [DRAFT_NOTE] + list(limitations or [])
    return envelope("compute_route", "error", inputs, list(evidence or []), reason, limits,
                    **_base_fields())


def _insufficient(inputs: dict, reason: str, limitations: list[str], evidence: list[dict]) -> dict:
    limits = list(limitations)
    if DRAFT_NOTE not in limits:
        limits.append(DRAFT_NOTE)
    return envelope("compute_route", "insufficient_data", inputs, evidence, reason, limits, **_base_fields())


def _dedupe(items) -> list[str]:
    out: list[str] = []
    for item in items:
        if isinstance(item, str) and item and item not in out:
            out.append(item)
    return out


def _snap_sentence(label: str, original: tuple[float, float],
                   moved: tuple[float, float], distance_km: float) -> str:
    """C1 disclosure for a moved land endpoint (same text in reason + limitations)."""
    return (
        f"{label.capitalize()} point was on land at ({original[0]:.4f}, {original[1]:.4f}); "
        f"moved to the nearest GEBCO sea cell outside every zone at "
        f"({moved[0]:.4f}, {moved[1]:.4f}), {distance_km:.2f} km away. "
        "The moved point is not an official harbour or departure point."
    )


# --------------------------------------------------------------------------
# Evidence helpers (evidence.schema.json requires IST times, ids, source)
# --------------------------------------------------------------------------

def _zones_evidence(path: Path, lat: float, lon: float, when: datetime, n_zones: int) -> dict:
    # Same evidence_id/fields as tools/geofence.py so the orchestrator's
    # evidence merge (by id) shows the zone registry once for a route answer.
    return build_evidence(
        ev_id="ev_geofence_registry", source_id="geofence_registry",
        dataset_id="data/geofences/zones.geojson", url=None, data_kind="static",
        variables=["restricted_zones"], lat=lat, lon=lon, valid_at=when,
        fetched_at=file_fetched_at(path), resolution_km=None, is_fixture=False,
        snapped_km=None, snapped=False, time_offset_min=0, step_min=60,
        static=True,
        reason=f"Curated list of {n_zones} official zone(s); each zone keeps its own source.",
    )


def _waves_evidence(info: dict, start: tuple[float, float]) -> dict:
    spec = COPERNICUS_DATASETS["waves"]
    valid_at: datetime = info["valid_at"]
    return build_evidence(
        ev_id=f"ev_cmems_waves_{valid_at:%Y%m%d%H%M}", source_id="copernicus_marine",
        dataset_id=spec.dataset_id, url=spec.url, data_kind="forecast",
        variables=["wave_height_m"], lat=start[0], lon=start[1], valid_at=valid_at,
        fetched_at=info["fetched_at"], resolution_km=spec.resolution_km,
        is_fixture=info["is_fixture"], snapped_km=None, snapped=False,
        time_offset_min=info["offset_min"], step_min=spec.step_minutes,
        checksum=sha256_of(info["path"]),
        reason=(
            f"Copernicus Marine {spec.dataset_id} model forecast for {ist_iso(valid_at)}, "
            "sampled at the nearest valid ocean cell (within the snap limit) for each GEBCO "
            "route cell; the evidence location shown is the route start."
        ),
    )


def _wind_evidence(info: dict, start: tuple[float, float]) -> dict:
    valid_at: datetime = info["valid_at"]
    return build_evidence(
        ev_id=f"ev_openmeteo_{valid_at:%Y%m%d%H%M}", source_id="open_meteo",
        dataset_id="open-meteo forecast API (best_match model mix)",
        url=SOURCES["open_meteo"]["url"], data_kind="forecast",
        variables=["wind_speed_ms"], lat=start[0], lon=start[1], valid_at=valid_at,
        fetched_at=info["fetched_at"], resolution_km=25.0,
        is_fixture=info["is_fixture"], snapped_km=None, snapped=False,
        time_offset_min=info["offset_min"], step_min=60,
        reason=(
            f"Open-Meteo hourly model forecast for {ist_iso(valid_at)}, sampled at the "
            "nearest grid point (within the configured max distance) for each GEBCO route "
            "cell; the evidence location shown is the route start."
        ),
    )


# --------------------------------------------------------------------------
# Wave grid resampling (Copernicus waves -> GEBCO cells)
# --------------------------------------------------------------------------

def _nearest_axis_index(axis: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Index of the nearest coordinate on a strictly increasing 1-D axis."""
    if axis.size == 1:
        return np.zeros(values.shape, dtype=np.int32)
    idx = np.searchsorted(axis, values)
    hi = np.clip(idx, 1, axis.size - 1)
    lo = hi - 1
    choose_lo = np.abs(values - axis[lo]) <= np.abs(axis[hi] - values)
    return np.where(choose_lo, lo, hi).astype(np.int32)


def _resample_waves(field: np.ndarray, w_lats: np.ndarray, w_lons: np.ndarray,
                    grid_lats: np.ndarray, grid_lons: np.ndarray) -> np.ndarray:
    """Nearest valid Copernicus ocean cell (<= snap limit) for every GEBCO cell.

    NaN/land wave cells are snapped to the nearest valid cell within
    max(settings.snap_max_km, 1.5 * waves resolution) exactly like the point
    sampler; if none exists the GEBCO cell stays NaN (missing, disclosed).
    """
    i_near = _nearest_axis_index(w_lats, grid_lats)
    j_near = _nearest_axis_index(w_lons, grid_lons)
    base = field[np.ix_(i_near, j_near)]
    base_valid = np.isfinite(base)
    out = np.where(base_valid, base, np.nan)

    if not base_valid.all():
        li, lj = np.nonzero(~base_valid)
        glat = grid_lats[li]
        glon = grid_lons[lj]
        bi = i_near[li]
        bj = j_near[lj]
        # Mirror tools/common.py + connectors/copernicus_marine_connector.py:
        # snap land/NaN cells up to max(SNAP_MAX_KM, SNAP_RESOLUTION_FACTOR x cell size).
        max_km = max(settings.snap_max_km,
                     SNAP_RESOLUTION_FACTOR * COPERNICUS_DATASETS["waves"].resolution_km)

        # Search offsets are computed from the actual grid spacing so the window
        # always covers max_km (for the 15 arc-min wave grid this is +-2 cells).
        lat_step = float(np.median(np.abs(np.diff(w_lats)))) if w_lats.size > 1 else 0.0
        lon_step = float(np.median(np.abs(np.diff(w_lons)))) if w_lons.size > 1 else 0.0
        max_abs_lat = float(min(89.0, max(abs(w_lats[0]), abs(w_lats[-1]))))
        lat_reach = int(math.ceil(max_km / (lat_step * DEGREE_KM))) if lat_step > 0 else 0
        lon_km_per_deg = DEGREE_KM * max(math.cos(math.radians(max_abs_lat)), 1e-6)
        lon_reach = int(math.ceil(max_km / (lon_step * lon_km_per_deg))) if lon_step > 0 else 0
        lat_reach = max(1, lat_reach)
        lon_reach = max(1, lon_reach)

        best = np.full(li.size, math.inf, dtype="float64")
        best_val = np.full(li.size, np.nan, dtype="float64")
        for di in range(-lat_reach, lat_reach + 1):
            ci = bi + di
            in_i = (ci >= 0) & (ci < w_lats.size)
            if not in_i.any():
                continue
            ci_safe = np.clip(ci, 0, w_lats.size - 1)
            for dj in range(-lon_reach, lon_reach + 1):
                cj = bj + dj
                ok = in_i & (cj >= 0) & (cj < w_lons.size)
                if not ok.any():
                    continue
                cj_safe = np.clip(cj, 0, w_lons.size - 1)
                val = field[ci_safe, cj_safe]
                idx = np.nonzero(ok & np.isfinite(val))[0]
                if idx.size == 0:
                    continue
                dist = haversine_km(glat[idx], glon[idx], w_lats[ci_safe[idx]], w_lons[cj_safe[idx]])
                better = dist < best[idx]
                sel = idx[better]
                best[sel] = dist[better]
                best_val[sel] = val[sel]
        within = best <= max_km
        out[li[within], lj[within]] = best_val[within]
    return out


def _load_waves(grid, when: datetime) -> tuple[dict | None, str | None]:
    """Locate/load waves for `when` and resample VHM0 onto the GEBCO grid."""
    spec = COPERNICUS_DATASETS["waves"]
    found = None
    cache = settings.data_dir / "processed" / "copernicus" / spec.file_name
    fixture = settings.data_dir / "fixtures" / "copernicus" / spec.file_name
    if settings.data_mode in ("auto", "live") and cache.exists():
        found = (cache, False)
    elif settings.data_mode in ("auto", "fixtures") and fixture.exists():
        found = (fixture, True)
    if found is None:
        return None, "No waves data file is available (run scripts/refresh_data.py)."
    path, is_fixture = found
    try:
        ds = load_nc(path)
        times = times_utc(ds)
        # Same nearest-time tolerance as CopernicusMarineConnector.sample (W3/W1).
        hit = nearest_time(times, when, spec.step_minutes / 2 + 5)
        if hit is None:
            return None, (f"Waves data covers {ist_iso(times[0])} to {ist_iso(times[-1])}, "
                          "not the requested time.")
        t_idx, offset_min = hit
        field = field_at(ds, "VHM0", t_idx)
        w_lats = np.asarray(ds["latitude"].values, dtype="float64")
        w_lons = np.asarray(ds["longitude"].values, dtype="float64")
    except Exception as exc:  # malformed NetCDF is disclosed, never inflated to ok
        log.exception("compute_route: waves file could not be read")
        return None, f"Waves data could not be read ({type(exc).__name__})."

    raw = _resample_waves(field, w_lats, w_lons, grid.lats, grid.lons)
    info = {
        "raw": raw,
        "path": path,
        "is_fixture": is_fixture,
        "valid_at": to_ist(times[t_idx]),
        "offset_min": float(offset_min),
        "fetched_at": file_fetched_at(path),
        "seen_min": float(np.nanmin(field)) if np.isfinite(field).any() else None,
        "seen_max": float(np.nanmax(field)) if np.isfinite(field).any() else None,
    }
    return info, None


# --------------------------------------------------------------------------
# Wind grid resampling (Open-Meteo points -> GEBCO cells)
# --------------------------------------------------------------------------

# Open-Meteo grid step (source_registry.OPEN_METEO_GRID_STEP_DEG) is reused ONLY
# as a spatial-hash bin size; distances are always exact haversine km below.
_WIND_BIN_DEG = OPEN_METEO_GRID_STEP_DEG
# Mirrors OpenMeteoConnector.sample's nearest_time tolerance for hourly model data
# (backend/app/connectors/open_meteo_connector.py); it is not a new threshold.
_WIND_TIME_TOLERANCE_MIN = 35


def _wind_nearest_indices(grid, path: Path) -> np.ndarray:
    """Exact nearest Open-Meteo point index for every GEBCO cell, or -1.

    A 0.25-degree spatial hash keeps the exact nearest-point search fast
    (357 points over 1.15M GEBCO cells would be too slow naively). A point
    more than `settings.open_meteo_max_km` away is -1 (missing). Results are
    cached by grid file/coords and wind file mtime; deterministic tie-breaking
    uses the lower point index.
    """
    max_km = float(settings.open_meteo_max_km)
    try:
        wind_mtime = path.stat().st_mtime_ns
    except OSError:
        wind_mtime = 0
    key = (
        str(grid.path), getattr(grid, "path", path).stat().st_mtime_ns if grid.path.exists() else 0,
        grid.lats.shape, grid.lons.shape,
        float(grid.lats[0]), float(grid.lats[-1]), float(grid.lons[0]), float(grid.lons[-1]),
        str(path), wind_mtime, max_km,
    )
    cached = _WIND_INDEX_CACHE.get(key)
    if cached is not None:
        return cached

    g = load_open_meteo_grid(path)
    plat = np.asarray(g["lats"], dtype="float64")
    plon = np.asarray(g["lons"], dtype="float64")
    nlat, nlon = grid.lats.size, grid.lons.size
    out = np.full((nlat, nlon), -1, dtype=np.int32)
    if plat.size == 0:
        return out

    bin_points: dict[tuple[int, int], list[int]] = {}
    for i in range(plat.size):
        bi = int(math.floor(plat[i] / _WIND_BIN_DEG))
        bj = int(math.floor(plon[i] / _WIND_BIN_DEG))
        bin_points.setdefault((bi, bj), []).append(i)

    qbi = np.floor(grid.lats / _WIND_BIN_DEG).astype(int)
    qbj = np.floor(grid.lons / _WIND_BIN_DEG).astype(int)
    rows_by_bin: dict[int, list[int]] = {}
    for r in range(nlat):
        rows_by_bin.setdefault(int(qbi[r]), []).append(r)
    cols_by_bin: dict[int, list[int]] = {}
    for c in range(nlon):
        cols_by_bin.setdefault(int(qbj[c]), []).append(c)

    max_abs_lat = float(min(89.0, max(abs(grid.lats[0]), abs(grid.lats[-1])) + _WIND_BIN_DEG))
    lower_km_per_bin = _WIND_BIN_DEG * DEGREE_KM * max(math.cos(math.radians(max_abs_lat)), 1e-6)

    def candidates_for(bi: int, bj: int, radius: int) -> list[int]:
        found: list[int] = []
        for a in range(bi - radius, bi + radius + 1):
            for b in range(bj - radius, bj + radius + 1):
                pts = bin_points.get((a, b))
                if pts:
                    found.extend(pts)
        return sorted(found)

    for bi, rows in rows_by_bin.items():
        row_arr = np.asarray(rows, dtype="int32")
        for bj, cols in cols_by_bin.items():
            col_arr = np.asarray(cols, dtype="int32")
            # Flatten this bin's GEBCO cells (row-major, deterministic order).
            rr = np.repeat(row_arr, col_arr.size)
            cc = np.tile(col_arr, row_arr.size)
            lat_flat = grid.lats[rr]
            lon_flat = grid.lons[cc]

            cand = candidates_for(bi, bj, 1)
            best_idx = np.full(rr.size, -1, dtype=np.int32)
            best_dist = np.full(rr.size, math.inf, dtype="float64")
            if cand:
                cand_arr = np.asarray(cand, dtype=np.int32)
                dist = haversine_km(lat_flat[:, None], lon_flat[:, None],
                                    plat[cand_arr][None, :], plon[cand_arr][None, :])
                pos = np.argmin(dist, axis=1)
                best_dist = dist[np.arange(rr.size), pos]
                best_idx = cand_arr[pos]
            # After a radius-r search, any point outside that bin square is at
            # least r * lower_km_per_bin away. If the current nearest candidate
            # is farther than that bound, expand to the radius that guarantees
            # we cover the configured max distance exactly.
            need_expand = best_dist > lower_km_per_bin
            if need_expand.any():
                expand_radius = max(1, int(math.ceil(max_km / lower_km_per_bin)))
                cand_wide = candidates_for(bi, bj, expand_radius)
                if cand_wide:
                    sel = np.nonzero(need_expand)[0]
                    cand_arr = np.asarray(cand_wide, dtype=np.int32)
                    dist = haversine_km(lat_flat[sel][:, None], lon_flat[sel][:, None],
                                        plat[cand_arr][None, :], plon[cand_arr][None, :])
                    pos = np.argmin(dist, axis=1)
                    d_best = dist[np.arange(sel.size), pos]
                    better = d_best < best_dist[sel]
                    sel2 = sel[better]
                    best_dist[sel2] = d_best[better]
                    best_idx[sel2] = cand_arr[pos[better]]
            within = best_dist <= max_km
            out[rr[within], cc[within]] = best_idx[within]

    if len(_WIND_INDEX_CACHE) >= _WIND_INDEX_CACHE_LIMIT:
        _WIND_INDEX_CACHE.clear()
    _WIND_INDEX_CACHE[key] = out
    return out


def _load_wind(grid, when: datetime) -> tuple[dict | None, str | None]:
    """Locate/load Open-Meteo wind speed for `when` on the GEBCO grid."""
    found = OpenMeteoConnector().locate()
    if found is None:
        return None, "No weather data file is available (run scripts/refresh_data.py)."
    path, is_fixture = found
    try:
        g = load_open_meteo_grid(path)
    except Exception as exc:
        log.exception("compute_route: Open-Meteo grid could not be read")
        return None, f"Weather data could not be read ({type(exc).__name__})."

    points = g["points"]
    values = np.full(len(points), np.nan, dtype="float64")
    first_valid: tuple[datetime, float] | None = None
    for i, point in enumerate(points):
        hit = nearest_time(g["times"][i], when, _WIND_TIME_TOLERANCE_MIN)
        if hit is None:
            continue
        t_idx, offset_min = hit
        seq = point.get("hourly", {}).get("wind_speed_10m")
        if not isinstance(seq, list) or t_idx >= len(seq) or seq[t_idx] is None:
            continue
        val = float(seq[t_idx])
        if math.isfinite(val) and val >= 0.0:
            values[i] = val
            if first_valid is None:
                first_valid = (to_ist(g["times"][i][t_idx]), float(offset_min))

    if first_valid is None:
        times = g["times"][0] if g["times"] else []
        if times:
            return None, f"Weather data covers {ist_iso(times[0])} to {ist_iso(times[-1])}, not the requested time."
        return None, "Weather data has no usable forecast times."

    nearest = _wind_nearest_indices(grid, path)
    safe_idx = np.maximum(nearest, 0)
    raw = np.where(nearest >= 0, values[safe_idx], np.nan)
    info = {
        "raw": raw,
        "path": path,
        "is_fixture": is_fixture,
        "valid_at": first_valid[0],
        "offset_min": first_valid[1],
        "fetched_at": g["fetched_at"],
    }
    return info, None


# --------------------------------------------------------------------------
# Warnings / reason helpers
# --------------------------------------------------------------------------

def _warning_summary(alerts: list) -> str:
    first = alerts[0] if isinstance(alerts[0], dict) else {}
    issuer = str(first.get("issuer") or "official").strip()
    headline = str(first.get("headline") or first.get("category") or "active warning").strip()
    text = f"{issuer}: {headline}"
    if len(alerts) > 1:
        text += f" (+{len(alerts) - 1} more active warning(s))"
    return text


def _severe_band_text(rules: dict, factor_key: str) -> str:
    """Read the severe band's own text from the approved risk YAML (no hard-coding)."""
    spec = (rules.get("factors") or {}).get(factor_key) or {}
    for band in spec.get("bands") or []:
        if isinstance(band, dict) and band.get("level") == "severe":
            text = str(band.get("text") or "").strip()
            if text:
                return text
    return "severe band"


def compute_route(start=None, end=None, time=None, **extra) -> dict:
    """Plan a route and return a contract-valid RouteOutput envelope.

    Inputs (contract names, must stay as B registers them):
        start, end: {"lat": float, "lon": float} objects.
        time: ISO-8601 with the IST +05:30 offset (never Z / naive).
        extra: unknown keyword arguments are rejected as invalid input.

    Output:
        A dict validating against contracts/schemas/engine_io.schema.json#/$defs/RouteOutput.
        Never raises. Geometric impossibility / missing core inputs -> insufficient_data;
        malformed input or unreadable core files -> error; missing hazard/warning data
        -> partial with disclosure; complete result -> ok.
    """
    inputs = {"start": start, "end": end, "time": time}
    if extra:
        inputs.update(extra)
        return _error(inputs, f"Invalid input: unknown field(s): {', '.join(sorted(extra))}.")

    start_pt, err = _parse_location(start, "start")
    if err:
        return _error(inputs, err)
    end_pt, err = _parse_location(end, "end")
    if err:
        return _error(inputs, err)
    if time is None:
        return _error(inputs, "Invalid input: time is required in IST (+05:30).")
    try:
        when = parse_ist(time)
    except (TypeError, ValueError) as exc:
        return _error(inputs, f"Invalid input: {exc}.")

    slat, slon = start_pt
    elat, elon = end_pt

    # 1. Official static land/water grid (GEBCO) and zones (official registry).
    gebco = GebcoConnector()
    try:
        grid = gebco.load()
    except Exception as exc:
        log.exception("compute_route: GEBCO grid could not be read")
        return _error(inputs, f"GEBCO elevation data could not be read ({type(exc).__name__}).")
    if grid is None:
        return _insufficient(
            inputs,
            "Route could not be computed: no GEBCO elevation grid is available, so land and water "
            "cannot be distinguished.",
            ["Land and water were not checked because the GEBCO grid is missing; no path was produced."],
            [],
        )

    gebco_ev = grid.evidence(slat, slon, when)
    grid_note = (
        grid.warning + " Elevation is used only as a land/water mask (elevation >= 0 m blocked), "
        "not for depth, draft or navigation."
        if grid.warning else
        "GEBCO elevation is used only as a land/water mask (elevation >= 0 m blocked), "
        "not for depth, draft or navigation."
    )

    zones_path = settings.data_dir / _ZONES_FILE
    try:
        zones = load_zones(zones_path)
    except Exception as exc:
        log.exception("compute_route: geofence file could not be read")
        return _error(inputs, f"Geofence data could not be read ({type(exc).__name__}).",
                      [grid_note, f"GEBCO: {grid.dataset_id}."])
    if not zones:
        return _insufficient(
            inputs,
            "Route could not be computed: no geofence zones are loaded, so active restricted/protected "
            "areas cannot be excluded.",
            ["An empty zone list does NOT mean the area is unrestricted; no path was produced.",
             f"GEBCO: {grid.dataset_id} ({grid.metadata.get('version', 'version not recorded')})."],
            [gebco_ev],
        )

    active, unjudged = split_by_time(zones, when)
    zones_ev = _zones_evidence(zones_path, slat, slon, when, len(zones))
    base_evidence = [gebco_ev, zones_ev]

    # 1b. C1: move a land endpoint to the nearest GEBCO sea cell outside every
    # zone within 15 km. Water points and outside-grid points are unchanged so
    # all existing Gate F land/zone/coverage checks still run in the engine.
    effective_start, effective_end = start_pt, end_pt
    snap_sentences: list[str] = []
    snap_failures: list[str] = []
    try:
        snaps = {
            label: snap_land_endpoint(point[0], point[1], grid.lats, grid.lons,
                                      grid.elevation, zones)
            for label, point in (("start", start_pt), ("end", end_pt))
        }
    except Exception as exc:
        log.exception("compute_route endpoint snap check failed")
        return _error(inputs, f"Route endpoint check failed ({type(exc).__name__}).",
                      [grid_note], evidence=base_evidence)
    for label in ("start", "end"):
        snap = snaps[label]
        if snap["code"] == "no_sea_within_range":
            snap_failures.append(label)
        elif snap["moved"]:
            if label == "start":
                effective_start = snap["point"]
            else:
                effective_end = snap["point"]
            snap_sentences.append(
                _snap_sentence(label, snap["original"], snap["point"], snap["distance_km"])
            )
    if snap_failures:
        failure_parts = [
            f"The {label} point is on land or unknown elevation (GEBCO elevation >= 0 m), "
            f"and no GEBCO sea cell outside every zone was found within {ENDPOINT_SNAP_MAX_KM:g} km."
            for label in snap_failures
        ]
        reason = "Route could not be computed: " + " ".join(failure_parts)
        if snap_sentences:
            reason += " " + " ".join(snap_sentences)
        limits = list(snap_sentences) + [
            f"Endpoint relocation is limited to {ENDPOINT_SNAP_MAX_KM:g} km and only applies to a land "
            "point; the failed endpoint was not moved and no path was produced.",
            grid_note,
            "Gate F policy blocks any point where GEBCO elevation is >= 0 m; a moved endpoint is "
            "only a nearby sea cell, not an official harbour or departure point.",
        ]
        return _insufficient(inputs, reason, _dedupe(limits), base_evidence)

    # 2. Approved risk rules (only source of wave/wind penalty points).
    try:
        rules = load_rules()
        severe_points(rules)   # fail early on unusable rules
    except Exception as exc:
        log.exception("compute_route: risk rules could not be loaded")
        return _error(inputs, f"Risk rules could not be loaded ({type(exc).__name__}).",
                      [grid_note], evidence=base_evidence)

    # 3. Wave / wind grids and official warnings at the requested time.
    wave_info, wave_note = _load_waves(grid, when)
    wind_info, wind_note = _load_wind(grid, when)
    try:
        warnings_res = SachetConnector().sample(slat, slon, when)
    except Exception as exc:
        log.exception("compute_route: warning check failed")
        warnings_res = None
        warnings_error = f"Official warnings could not be checked ({type(exc).__name__})."
    else:
        warnings_error = None

    evidence = list(base_evidence)
    if wave_info is not None:
        evidence.append(_waves_evidence(wave_info, start_pt))
    if wind_info is not None:
        evidence.append(_wind_evidence(wind_info, start_pt))
    if warnings_res is not None:
        if warnings_res.evidence is not None:
            evidence.append(warnings_res.evidence)
        for ev in warnings_res.extra_evidence:
            if isinstance(ev, dict):
                evidence.append(ev)

    # 4. Run the pure A* engine (never mutates inputs). C1 uses the moved
    # endpoint only after its disclosure has been recorded above.
    try:
        result = plan_route(
            effective_start, effective_end, grid.lats, grid.lons, grid.elevation,
            active_zones=active,
            wave_raw=wave_info["raw"] if wave_info is not None else None,
            wind_raw=wind_info["raw"] if wind_info is not None else None,
            rules=rules,
        )
    except Exception as exc:
        log.exception("compute_route engine failed")
        return _error(inputs, f"Route could not be computed ({type(exc).__name__}).",
                      [grid_note], evidence=evidence)

    if not result.get("ok"):
        code = str(result.get("code") or "unknown")
        detail = str(result.get("detail") or "No route could be computed.")
        if code in ("start_land", "end_land"):
            reason = f"Route could not be computed: {detail}"
            limits = [
                grid_note,
                "Gate F policy blocks any point where GEBCO elevation is >= 0 m; an exact city/coast "
                "coordinate on land therefore cannot be used as a start or end.",
            ]
        elif code in ("start_zone", "end_zone"):
            reason = f"Route could not be computed: {detail}"
            limits = [
                "Geofence zones are excluded for safety (a point on a zone edge counts as inside).",
                grid_note,
            ]
        elif code in ("start_outside_grid", "end_outside_grid"):
            reason = f"Route could not be computed: {detail}"
            limits = [f"GEBCO coverage is the working region around the Mumbai-Goa coast: {grid.dataset_id}."]
        elif code in ("no_start_connection", "no_goal_connection", "unreachable"):
            reason = f"Route could not be computed: {detail}"
            limits = [
                "No continuous water path free of land and active zones was found on the GEBCO grid.",
                grid_note,
            ]
        else:
            return _error(inputs, f"Route could not be computed: {detail}",
                          [f"Internal code: {code}."], evidence=evidence)
        if snap_sentences:
            reason = f"{reason} " + " ".join(snap_sentences)
            limits = list(limits) + list(snap_sentences)
        return _insufficient(inputs, reason, _dedupe(limits), evidence)

    # 5. Assemble reason, limitations and hazards_avoided.
    alerts = list(warnings_res.alerts) if warnings_res is not None else []
    warnings_checked = bool(warnings_res is not None and warnings_res.checked)
    wave_available = wave_info is not None
    wind_available = wind_info is not None
    node_count = int(result["node_count"])
    missing_waves = int(result["missing_wave_nodes"])
    missing_winds = int(result["missing_wind_nodes"])
    severe_waves = int(result["severe_wave_count"])
    severe_winds = int(result["severe_wind_count"])

    lead_limits: list[str] = []
    if alerts:
        warn_text = _warning_summary(alerts)
        warn_limit = f"WARNING: Official warning active for this area: {warn_text}."
        lead_limits.append(warn_limit)
    severe_parts: list[str] = []
    if severe_waves > 0:
        severe_parts.append(
            f"{severe_waves} path cell(s) in the severe wave band "
            f"({_severe_band_text(rules, 'wave_height_m')})"
        )
    if severe_winds > 0:
        severe_parts.append(
            f"{severe_winds} path cell(s) in the severe wind band "
            f"({_severe_band_text(rules, 'wind_speed_kt')})"
        )
    if severe_parts:
        lead_limits.append(
            "WARNING: The computed path crosses " + " and ".join(severe_parts) +
            " of the proposed risk model; the route-cost penalty does not make this route safe."
        )

    status = "ok"
    partial_reasons: list[list[str]] = []
    if wave_info is None:
        status = "partial"
        partial_reasons.append([f"Wave height unavailable: {wave_note} No wave penalty was applied."])
    elif node_count > 0 and missing_waves > 0:
        status = "partial"
        partial_reasons.append([
            f"Wave height was missing on {missing_waves} of {node_count} path cells; "
            "no wave penalty was applied there."
        ])
    if wind_info is None:
        status = "partial"
        partial_reasons.append([f"Wind speed unavailable: {wind_note} No wind penalty was applied."])
    elif node_count > 0 and missing_winds > 0:
        status = "partial"
        partial_reasons.append([
            f"Wind speed was missing on {missing_winds} of {node_count} path cells; "
            "no wind penalty was applied there."
        ])
    if warnings_res is None:
        status = "partial"
        partial_reasons.append([warnings_error or "Official warnings were not checked."])
    elif not warnings_checked:
        status = "partial"
    if unjudged:
        status = "partial"

    limits: list[str] = list(lead_limits)
    # Gate F mandatory sentence: always present in both reason (below) and limitations.
    limits.append(DRAFT_NOTE)
    limits.extend(snap_sentences)
    limits.append(grid_note)
    limits.append(
        "Route cost uses the PROPOSED risk model - requires validation: wave and wind points "
        "come only from backend/app/engines/rules/risk_thresholds.yaml; current_penalty is 0 "
        "because no official current-speed threshold was adopted; cost values are relative "
        "route-cost units, not a safety guarantee."
    )
    for group in partial_reasons:
        limits.extend(group)
    if warnings_res is not None:
        if not warnings_checked:
            limits.append(_WARNINGS_NOT_CHECKED)
        limits.extend(warnings_res.notes)
    if alerts or warnings_res is not None:
        limits.append(_WARNINGS_TEXT_ONLY)
    if unjudged:
        limits.append(f"{len(unjudged)} seasonal zone(s) could not be judged because no time was given; "
                      "they were not excluded.")
    limits.append(
        f"{len(active)} active zone(s) excluded (restricted/protected, including "
        f"{sum(1 for z in active if not z.verified)} with approximate/unverified boundaries); "
        "zones are excluded for all vessel classes regardless of their applies_to note."
    )
    limits.append(
        "Seasonal zones are evaluated for the requested date in IST. Active zones are excluded "
        "conservatively (cells near a zone are blocked and every final segment is re-checked)."
    )
    if wave_info is not None:
        limits.append(
            "Wave height is the Copernicus Marine model forecast (nearest 3-hourly time), sampled "
            "at the nearest valid ocean cell within the snap limit of each GEBCO cell; it is not an observation."
        )
    if wind_info is not None:
        limits.append(
            f"Wind speed is the Open-Meteo hourly model forecast ({_OPEN_METEO_CREDIT}), sampled at "
            "the nearest grid point within the configured max distance of each GEBCO cell; it is not an observation."
        )
    limits = _dedupe(limits)

    reason_parts: list[str] = []
    if alerts:
        reason_parts.append(lead_limits[0])
    if severe_parts:
        reason_parts.append(lead_limits[-1])
    dist_km = float(result["distance_km"])
    dist_nm = float(result["distance_nm"])
    wave_pen = float(result["wave_penalty"])
    wind_pen = float(result["hazard_penalty"])
    total = float(result["total"])
    reason_parts.append(
        f"Route from ({slat:.4f}, {slon:.4f}) to ({elat:.4f}, {elon:.4f}) at {ist_iso(when)}: "
        f"{dist_km:.1f} km ({dist_nm:.1f} nm), avoiding land (GEBCO elevation >= 0 m) and "
        f"{len(active)} active official zone(s) among {len(zones)} loaded zones."
    )
    reason_parts.extend(snap_sentences)
    reason_parts.append(
        f"PROPOSED cost total {total:.2f}: distance {dist_km:.2f} + wave penalty {wave_pen:.2f} + "
        f"current penalty 0.00 + wind hazard penalty {wind_pen:.2f}; points come from the approved "
        "risk model - requires validation (risk_thresholds.yaml)."
    )
    if status == "partial":
        reason_parts.append("Partial result: some wave/wind or official-warning data were missing or "
                            "unconfirmed; see limitations.")
    reason_parts.append(DRAFT_NOTE)
    reason = " ".join(reason_parts)

    hazards_avoided = [
        {"type": "land",
         "description": "Route avoids land and unknown-elevation cells (GEBCO elevation >= 0 m blocked); "
                        "the final path was re-checked against the GEBCO cell grid."},
        {"type": "geofence",
         "description": f"Route avoids {len(active)} active official zone(s) (restricted/protected); "
                        "every final segment was re-checked against the original zone geometries."},
    ]
    if wave_available and missing_waves == 0 and severe_waves == 0:
        hazards_avoided.append({
            "type": "high_waves",
            "description": f"No path cell is in the severe wave band ({_severe_band_text(rules, 'wave_height_m')}); "
                           "lower wave bands appear only as route-cost penalties.",
        })
    if wind_available and missing_winds == 0 and severe_winds == 0:
        hazards_avoided.append({
            "type": "strong_wind",
            "description": f"No path cell is in the severe wind band ({_severe_band_text(rules, 'wind_speed_kt')}); "
                           "lower wind bands appear only as route-cost penalties.",
        })
    if warnings_checked and not alerts:
        hazards_avoided.append({
            "type": "official_warning_area",
            "description": "No active official IMD/INCOIS warning for this area was found in the "
                           "checked SACHET/curated warning sources at the requested time.",
        })

    path_coords = [[float(lon), float(lat)] for lat, lon in result["path_latlon"]]
    try:
        json.dumps(path_coords)
    except (TypeError, ValueError):
        return _error(inputs, "Route geometry could not be serialised.", [], evidence=evidence)

    return envelope(
        "compute_route", status, inputs, evidence, reason, limits,
        path={"type": "LineString", "coordinates": path_coords},
        distance_km=dist_km,
        distance_nm=dist_nm,
        cost_breakdown={
            "distance": dist_km,
            "wave_penalty": wave_pen,
            "current_penalty": 0.0,
            "hazard_penalty": wind_pen,
            "total": total,
        },
        hazards_avoided=hazards_avoided,
        disclaimer=DISCLAIMER,
    )
