"""Pure deterministic A* route engine for ORCA (no I/O, no clock, no randomness).

What it is
    Plans a sea route between two (lat, lon) points on the GEBCO elevation grid:
    - land is blocked where GEBCO elevation >= 0 m (Gate F, approved 28 Dec 2026);
    - every active official geofence zone is blocked (including zones between
      adjacent cell centres, via a conservative buffer + final re-check);
    - wave and wind cost points come ONLY from the approved risk YAML via
      `band_points` (no invented thresholds/penalties);
    - the PROPOSED cost is `distance_km` base + wave points applied as
      `distance_km * wave_points / 100` + wind points into `hazard_penalty` the
      same way; current_penalty is 0 (no current-speed threshold was approved);
    - the heuristic is straight-line great-circle km, admissible because every
      edge cost is at least its great-circle length;
    - the final path is re-checked against land (cell-rectangle traversal for
      every segment, including start/end legs) and all active zones (original
      Shapely geometries) before it is returned.

Who calls it
    `backend/app/tools/route.py` only. B calls `compute_route`; it never imports
    this module directly.

What it must never do
    - Invent a coastline, depth, draft limit, safe threshold or penalty band.
    - Return a path that crosses land or an active zone.
    - Let a missing wave/wind value become a positive penalty or hide that it
      was missing (the tool uses the missing counters + `status="partial"`).
    - Use randomness or the wall clock. Heap ties are broken by cell index so
      repeated calls are identical.
"""
from __future__ import annotations

import heapq
import math
from array import array
from typing import Iterable

import numpy as np
import shapely
from shapely.geometry import LineString

from app.engines.distance_engine import DEGREE_KM
from app.engines.geofence_engine import violating_segments
from app.processing.point_extractor import haversine_km

# Eight connected grid moves, in a fixed deterministic order.
_MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))

# C1 (approved 29 Dec 2026): a route endpoint on land may move to the nearest
# GEBCO sea cell outside every loaded zone, at most 15 km from the original
# point. This is a display/usage convenience only; it is not an official
# harbour, departure point or safe depth and every other Gate F check still runs.
ENDPOINT_SNAP_MAX_KM = 15.0

# Connection search around the exact start/end point. Gate F does not define a
# snap radius; this only bridges an exact coordinate to the nearest usable grid
# centre (normally the cell containing it) and every connection leg is checked
# against land and active zones before use.
DEFAULT_MAX_CONNECT_CELLS = 8
DEFAULT_MAX_CONNECT_CANDIDATES = 8

# Buffer safety factor for blocking zones at cell centres. The buffer radius is
# half the largest adjacent-cell diagonal plus 5% safety, so a segment between
# two unblocked adjacent centres cannot pass through a buffered zone. The final
# path is still re-checked against the original zone geometries.
_ZONE_BUFFER_SAFETY = 1.05


class RouteRuleError(ValueError):
    """Invalid/unusable approved risk rules passed to the pure engine."""


def severe_points(rules: dict) -> float:
    """Return the minimum score whose configured level is `severe` (YAML-driven)."""
    bands = rules.get("score_to_level") if isinstance(rules, dict) else None
    if not isinstance(bands, list) or not bands:
        raise RouteRuleError("risk rules have no score_to_level bands")
    severe = [float(b["min"]) for b in bands if isinstance(b, dict) and b.get("level") == "severe"]
    if not severe:
        raise RouteRuleError("risk rules have no severe score band")
    return min(severe)


def band_points(values, factor_key: str, rules: dict):
    """Map raw measurements to approved risk points from `rules['factors']`.

    The thresholds, conversion factor, boundary rule and point values are read
    from `risk_thresholds.yaml` (passed as `rules`) -- nothing is re-defined here.
    Missing/NaN/negative values become NaN (not scored, never silently zero).
    For scalar input a float (or NaN) is returned; otherwise a float64 array.
    """
    if not isinstance(rules, dict) or not isinstance(rules.get("factors"), dict):
        raise RouteRuleError("risk rules have no factors mapping")
    spec = rules["factors"].get(factor_key)
    if not isinstance(spec, dict):
        raise RouteRuleError(f"risk rules have no factor {factor_key!r}")
    bands = spec.get("bands")
    if not isinstance(bands, list) or not bands:
        raise RouteRuleError(f"{factor_key}: no bands")
    bounds = spec.get("bounds", "upper_inclusive")
    if bounds not in ("upper_inclusive", "lower_inclusive"):
        raise RouteRuleError(f"{factor_key}: unsupported bounds {bounds!r}")
    tolerance = float(spec.get("boundary_tolerance", 0.0))
    if not math.isfinite(tolerance) or tolerance < 0:
        raise RouteRuleError(f"{factor_key}: invalid boundary_tolerance")

    scalar = np.ndim(values) == 0
    vals = np.asarray(values, dtype="float64")
    out = np.full(vals.shape, np.nan, dtype="float64")
    valid = np.isfinite(vals) & (vals >= 0.0)
    work = vals.copy()
    if spec.get("convert_from") == "m/s":
        # The approved YAML gives the exact conversion factor (1 kt = 1852/3600 m/s).
        factor = float(spec.get("factor") or (3600.0 / 1852.0))
        if not math.isfinite(factor) or factor <= 0:
            raise RouteRuleError(f"{factor_key}: invalid conversion factor")
        work = work * factor

    assigned = np.zeros(vals.shape, dtype=bool)
    for band in bands:
        if not isinstance(band, dict):
            raise RouteRuleError(f"{factor_key}: band is not a mapping")
        upper = band.get("max")
        raw_points = band.get("points")
        if isinstance(raw_points, bool) or not isinstance(raw_points, (int, float)) or not math.isfinite(float(raw_points)):
            raise RouteRuleError(f"{factor_key}: band points must be a finite number")
        points = float(raw_points)
        if not 0.0 <= points <= 100.0:
            raise RouteRuleError(f"{factor_key}: band points outside 0..100")
        if upper is None:
            mask = valid & ~assigned
        else:
            if isinstance(upper, bool) or not isinstance(upper, (int, float)) or not math.isfinite(float(upper)):
                raise RouteRuleError(f"{factor_key}: band max must be finite or null")
            upper_f = float(upper)
            if bounds == "upper_inclusive":
                # WMO boundary rule: the exact upper bound belongs to this band.
                mask = valid & ~assigned & (work <= upper_f)
            else:
                # IMD lower-bound inclusive: value < upper - tolerance stays below.
                mask = valid & ~assigned & (work < upper_f - tolerance)
        out[mask] = points
        assigned |= mask
    return float(out) if scalar else out


def _validated_grid(lats, lons, elevation):
    la = np.asarray(lats, dtype="float64")
    lo = np.asarray(lons, dtype="float64")
    el = np.asarray(elevation, dtype="float64")
    if la.ndim != 1 or lo.ndim != 1 or la.size < 2 or lo.size < 2:
        raise ValueError("grid needs at least two 1-D lat and lon coordinates")
    if el.shape != (la.size, lo.size):
        raise ValueError("elevation shape must match (lat, lon)")
    if not (np.all(np.isfinite(la)) and np.all(np.isfinite(lo))):
        raise ValueError("grid coordinates must be finite")
    if not (np.all(np.diff(la) > 0) and np.all(np.diff(lo) > 0)):
        raise ValueError("grid coordinates must be strictly increasing")
    return la, lo, el


def _edges(axis: np.ndarray) -> np.ndarray:
    """Cell boundaries midway between centres, extended half a step beyond ends."""
    out = np.empty(axis.size + 1, dtype="float64")
    out[1:-1] = (axis[:-1] + axis[1:]) / 2.0
    out[0] = axis[0] - (axis[1] - axis[0]) / 2.0
    out[-1] = axis[-1] + (axis[-1] - axis[-2]) / 2.0
    return out


def _point_cell(lat: float, lon: float, lat_edges: np.ndarray, lon_edges: np.ndarray):
    if not (lat_edges[0] <= lat <= lat_edges[-1] and lon_edges[0] <= lon <= lon_edges[-1]):
        return None
    i = int(np.searchsorted(lat_edges, lat, side="right") - 1)
    j = int(np.searchsorted(lon_edges, lon, side="right") - 1)
    i = min(max(i, 0), lat_edges.size - 2)
    j = min(max(j, 0), lon_edges.size - 2)
    return i, j


def _segment_intersects_rect(lat1, lon1, lat2, lon2, lat_min, lat_max, lon_min, lon_max) -> bool:
    """Liang-Barsky segment/axis-aligned rectangle intersection (inclusive)."""
    dx, dy = lon2 - lon1, lat2 - lat1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, lon1 - lon_min), (dx, lon_max - lon1),
                 (-dy, lat1 - lat_min), (dy, lat_max - lat1)):
        if p == 0.0:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _segment_hits_land(lat1, lon1, lat2, lon2, lat_edges, lon_edges, elevation) -> bool:
    """True if the straight (lon, lat) segment touches any land/unknown cell box.

    Land is elevation >= 0 m (Gate F). Non-finite elevations are treated as
    blocked (safe side) rather than guessed as water. Cell boxes come from the
    GEBCO coordinate midpoints; this catches corner clipping that endpoint-only
    checks would miss, including diagonal moves next to a land cell.
    """
    if not (math.isfinite(lat1) and math.isfinite(lon1) and math.isfinite(lat2) and math.isfinite(lon2)):
        return True
    lat_lo, lat_hi = (lat1, lat2) if lat1 <= lat2 else (lat2, lat1)
    lon_lo, lon_hi = (lon1, lon2) if lon1 <= lon2 else (lon2, lon1)
    nlat, nlon = elevation.shape
    # Candidate cell range covering the segment's bounding box; expand by one
    # cell so boundary/exact-edge cases are never skipped.
    i0 = int(np.searchsorted(lat_edges, lat_lo, side="right")) - 1
    i1 = int(np.searchsorted(lat_edges, lat_hi, side="left"))
    j0 = int(np.searchsorted(lon_edges, lon_lo, side="right")) - 1
    j1 = int(np.searchsorted(lon_edges, lon_hi, side="left"))
    i0, i1 = max(0, i0 - 1), min(nlat - 1, i1 + 1)
    j0, j1 = max(0, j0 - 1), min(nlon - 1, j1 + 1)
    for i in range(i0, i1 + 1):
        if i < 0 or i >= nlat:
            continue
        lat_min, lat_max = float(lat_edges[i]), float(lat_edges[i + 1])
        for j in range(j0, j1 + 1):
            if j < 0 or j >= nlon:
                continue
            elev = elevation[i, j]
            if np.isfinite(elev) and elev < 0.0:
                continue
            if _segment_intersects_rect(lat1, lon1, lat2, lon2, lat_min, lat_max,
                                        float(lon_edges[j]), float(lon_edges[j + 1])):
                return True
    return False


def _spacing(grid_lat: np.ndarray, grid_lon: np.ndarray, nlat: int, nlon: int):
    """Per-row horizontal/vertical edge lengths in km for the A* cost only."""
    dx_row = np.asarray(haversine_km(grid_lat, grid_lon[0], grid_lat, grid_lon[1]), dtype="float64")
    dy_row = np.empty(nlat, dtype="float64")
    if nlat > 1:
        dy_row[:-1] = haversine_km(grid_lat[:-1], grid_lon[0], grid_lat[1:], grid_lon[0])
        dy_row[-1] = dy_row[-2]
    else:
        dy_row[:] = 0.0
    return dx_row, dy_row


def _zone_buffer_deg(lats: np.ndarray, lons: np.ndarray) -> float:
    """Conservative degree buffer >= half the largest adjacent-cell diagonal."""
    from app.engines.distance_engine import DEGREE_KM
    max_abs_lat = float(max(abs(lats[0]), abs(lats[-1])))
    cos_min = max(math.cos(math.radians(max_abs_lat)), 1e-6)
    dlat = float(np.max(np.abs(np.diff(lats)))) if lats.size > 1 else 0.0
    dlon = float(np.max(np.abs(np.diff(lons)))) if lons.size > 1 else 0.0
    dy_km = dlat * DEGREE_KM
    dx_km = dlon * DEGREE_KM * cos_min
    half_diag_km = 0.5 * math.hypot(dx_km, dy_km)
    min_km_per_deg = DEGREE_KM * cos_min
    return (half_diag_km * _ZONE_BUFFER_SAFETY) / min_km_per_deg


def _active_zone_geometries(active_zones: Iterable) -> list:
    geoms = []
    for z in active_zones:
        g = getattr(z, "geometry", None)
        if g is not None:
            geoms.append(g)
    return geoms


def _zone_union(geoms):
    if not geoms:
        return None
    return shapely.union_all(geoms)


def _has_zone_at_point(zones, lat, lon) -> list:
    """Original (unbuffered) active zones containing/touching a point."""
    hits = []
    for z in zones:
        geom = getattr(z, "geometry", None)
        if geom is not None and shapely.intersects_xy(geom, lon, lat):
            hits.append(z)
    return hits


def snap_land_endpoint(lat, lon, lats, lons, elevation, zones=(), *,
                       max_km: float = ENDPOINT_SNAP_MAX_KM) -> dict:
    """Move a land endpoint to the nearest GEBCO sea cell outside every zone (C1).

    Only a point whose GEBCO cell is land/unknown (elevation >= 0 m or not
    finite) is moved. A point on water or outside the grid is returned unchanged
    so the normal Gate F checks and messages still apply. Candidate cells are
    finite sea cells (elevation < 0 m) whose centre is not inside or touching
    any zone passed in `zones` (all loaded zones, so a moved point never lands
    on any zone). Distances are exact haversine kilometres from the original
    point to the candidate cell centre; ties are broken deterministically by
    (lat index, lon index). `max_km` is the approved 15 km C1 limit.
    """
    lat_arr, lon_arr, elev = _validated_grid(lats, lons, elevation)
    lat_f, lon_f = float(lat), float(lon)
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)
            and -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        raise ValueError("point must be finite coordinates in valid ranges")
    max_km_f = float(max_km)
    if not math.isfinite(max_km_f) or max_km_f <= 0.0:
        raise ValueError("max_km must be a positive finite number")

    original = (lat_f, lon_f)
    unchanged = {"original": original, "point": original, "moved": False,
                 "distance_km": 0.0, "code": None}
    lat_edges, lon_edges = _edges(lat_arr), _edges(lon_arr)
    cell = _point_cell(lat_f, lon_f, lat_edges, lon_edges)
    if cell is None:
        return {**unchanged, "code": "outside_grid"}
    here = float(elev[cell])
    if math.isfinite(here) and here < 0.0:
        return unchanged
    no_sea = {"original": original, "point": None, "moved": False,
              "distance_km": None, "code": "no_sea_within_range"}

    lat_step = float(np.median(np.abs(np.diff(lat_arr)))) if lat_arr.size > 1 else 0.0
    lon_step = float(np.median(np.abs(np.diff(lon_arr)))) if lon_arr.size > 1 else 0.0
    pad_lat = max_km_f / DEGREE_KM + lat_step
    max_abs_lat = float(min(89.0, abs(lat_f) + max_km_f / DEGREE_KM))
    cos_min = max(math.cos(math.radians(max_abs_lat)), 1e-6)
    pad_lon = max_km_f / (DEGREE_KM * cos_min) + lon_step
    i0 = int(np.searchsorted(lat_arr, lat_f - pad_lat, side="left"))
    i1 = int(np.searchsorted(lat_arr, lat_f + pad_lat, side="right"))
    j0 = int(np.searchsorted(lon_arr, lon_f - pad_lon, side="left"))
    j1 = int(np.searchsorted(lon_arr, lon_f + pad_lon, side="right"))
    if i0 >= i1 or j0 >= j1:
        return no_sea

    sub = elev[i0:i1, j0:j1]
    ii, jj = np.nonzero(np.isfinite(sub) & (sub < 0.0))
    if ii.size == 0:
        return no_sea
    gi = ii + i0
    gj = jj + j0
    cand_lat = lat_arr[gi]
    cand_lon = lon_arr[gj]
    dist = np.asarray(haversine_km(lat_f, lon_f, cand_lat, cand_lon), dtype="float64")
    keep = dist <= max_km_f

    zone_geoms = _active_zone_geometries(zones)
    zone_union = _zone_union(zone_geoms)
    if zone_union is not None and not zone_union.is_empty:
        inside = np.asarray(shapely.intersects_xy(zone_union, cand_lon, cand_lat), dtype=bool)
        if inside.shape != keep.shape:
            inside = np.broadcast_to(inside, keep.shape)
        keep &= ~inside
    if not keep.any():
        return no_sea

    valid = np.nonzero(keep)[0]
    # Deterministic tie-break: shortest haversine distance, then grid indices.
    order = np.lexsort((gj[valid], gi[valid], dist[valid]))
    pick = int(valid[int(order[0])])
    moved = (float(cand_lat[pick]), float(cand_lon[pick]))
    moved_km = float(dist[pick])
    if not (moved_km <= max_km_f):
        return no_sea
    return {"original": original, "point": moved, "moved": True,
            "distance_km": moved_km, "code": None}


def _connection_candidates(lat_exact, lon_exact, cell, allowed_flat, zone_union_orig,
                           lats, lons, lat_edges, lon_edges, elevation, nlat, nlon,
                           max_cells, max_candidates):
    """Nearest usable grid centres reachable by a clear straight leg."""
    if cell is None:
        return []
    ci, cj = cell
    i_lo, i_hi = max(0, ci - max_cells), min(nlat - 1, ci + max_cells)
    j_lo, j_hi = max(0, cj - max_cells), min(nlon - 1, cj + max_cells)
    ii, jj = np.meshgrid(np.arange(i_lo, i_hi + 1), np.arange(j_lo, j_hi + 1), indexing="ij")
    ids = (ii * nlon + jj).ravel()
    ids = ids[allowed_flat[ids]]
    if ids.size == 0:
        return []
    la = lats[ids // nlon]
    lo = lons[ids % nlon]
    dist = haversine_km(lat_exact, lon_exact, la, lo)
    order = np.lexsort((ids, dist))
    out = []
    for idx in order:
        if len(out) >= max_candidates:
            break
        node = int(ids[idx])
        i, j = divmod(node, nlon)
        nlat_v, nlon_v = float(lats[i]), float(lons[j])
        leg_len = float(dist[idx])
        if _segment_hits_land(lat_exact, lon_exact, nlat_v, nlon_v, lat_edges, lon_edges, elevation):
            continue
        if zone_union_orig is not None:
            line = LineString([(lon_exact, lat_exact), (nlon_v, nlat_v)])
            if zone_union_orig.intersects(line):
                continue
        out.append((node, leg_len))
    return out


def plan_route(
    start: tuple[float, float],
    end: tuple[float, float],
    lats,
    lons,
    elevation,
    active_zones=(),
    wave_raw=None,
    wind_raw=None,
    rules: dict | None = None,
    max_connect_cells: int = DEFAULT_MAX_CONNECT_CELLS,
    max_connect_candidates: int = DEFAULT_MAX_CONNECT_CANDIDATES,
) -> dict:
    """Plan a route and return a deterministic result dictionary.

    Args:
        start, end: (lat, lon) in decimal degrees.
        lats, lons: strictly increasing 1-D GEBCO coordinate arrays.
        elevation: 2-D (lat, lon) GEBCO elevation in metres; >= 0 m is land.
        active_zones: active (time-filtered) geofence Zone objects.
        wave_raw, wind_raw: optional 2-D arrays shaped like elevation with raw
            wave height (m) / wind speed (m/s); NaN means missing.
        rules: approved risk rules mapping (risk_thresholds.yaml content).
        max_connect_cells / max_connect_candidates: bridge budget for exact
            start/end to nearby usable grid centres.

    Returns:
        On success: {"ok": True, "path_latlon": [(lat, lon), ...], "distance_km",
        "wave_penalty", "current_penalty", "hazard_penalty", "total",
        "severe_wave_count", "severe_wind_count", "missing_wave_nodes",
        "missing_wind_nodes", "active_zone_count", "node_count"}.
        On failure: {"ok": False, "code": str, "detail": str, ...}.

    Raises:
        ValueError / RouteRuleError for malformed grid/rules inputs (the tool
        turns these into a contract-valid error envelope).
    """
    if rules is None:
        raise RouteRuleError("approved risk rules are required for route penalties")
    active_zones = list(active_zones or [])
    lat_arr, lon_arr, elev = _validated_grid(lats, lons, elevation)
    nlat, nlon = lat_arr.size, lon_arr.size
    try:
        slat, slon = float(start[0]), float(start[1])
        elat, elon = float(end[0]), float(end[1])
    except (TypeError, ValueError, IndexError):
        raise ValueError("start/end must be (lat, lon) pairs")
    for label, la, lo in (("start", slat, slon), ("end", elat, elon)):
        if not (math.isfinite(la) and math.isfinite(lo) and -90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0):
            raise ValueError(f"{label} must be finite coordinates in valid ranges")

    severe_min = severe_points(rules)
    # Fail early on unusable rules even when hazard arrays are absent/missing,
    # so a route can never silently skip the approved penalty policy.
    band_points(0.0, "wave_height_m", rules)
    band_points(0.0, "wind_speed_kt", rules)
    lat_edges, lon_edges = _edges(lat_arr), _edges(lon_arr)

    # 1. Exact start/end land + zone checks (Gate F: elevation >= 0 is land).
    start_cell = _point_cell(slat, slon, lat_edges, lon_edges)
    end_cell = _point_cell(elat, elon, lat_edges, lon_edges)
    if start_cell is None:
        return {"ok": False, "code": "start_outside_grid",
                "detail": "The start point is outside the GEBCO grid coverage."}
    if end_cell is None:
        return {"ok": False, "code": "end_outside_grid",
                "detail": "The end point is outside the GEBCO grid coverage."}
    for label, la, lo, cell in (("start", slat, slon, start_cell), ("end", elat, elon, end_cell)):
        e = float(elev[cell[0], cell[1]])
        if not (math.isfinite(e) and e < 0.0):
            return {"ok": False, "code": f"{label}_land",
                    "detail": f"The {label} point is on land or unknown elevation (GEBCO elevation >= 0 m)."}
    zone_orig = _active_zone_geometries(active_zones)
    zone_union_orig = _zone_union(zone_orig)
    for label, la, lo in (("start", slat, slon), ("end", elat, elon)):
        hits = _has_zone_at_point(active_zones, la, lo)
        if hits:
            names = ", ".join(str(getattr(z, "name", getattr(z, "zone_id", "zone"))) for z in hits[:3])
            return {"ok": False, "code": f"{label}_zone",
                    "detail": f"The {label} point is inside active restricted zone(s): {names}."}

    # 2. Blocked grid: land/unknown + active zones (conservatively buffered so
    # no segment between two unblocked adjacent centres can clip a zone).
    water = np.isfinite(elev) & (elev < 0.0)
    zone_block = np.zeros((nlat, nlon), dtype=bool)
    buffer_deg = _zone_buffer_deg(lat_arr, lon_arr)
    if zone_orig:
        buffered = shapely.union_all([g.buffer(buffer_deg) for g in zone_orig])
        if buffered is not None and not buffered.is_empty:
            # Broadcast coordinate arrays to shapely's vectorised intersects_xy.
            flat = shapely.intersects_xy(buffered,
                                         np.broadcast_to(lon_arr[None, :], (nlat, nlon)),
                                         np.broadcast_to(lat_arr[:, None], (nlat, nlon)))
            zone_block = np.asarray(flat, dtype=bool).reshape((nlat, nlon))
    allowed = water & ~zone_block
    allowed_flat = allowed.ravel()

    # 3. Hazard grids (missing -> no penalty, but counted on the final path).
    if wave_raw is None:
        wave_pts = np.full((nlat, nlon), np.nan, dtype="float64")
    else:
        w_arr = np.asarray(wave_raw, dtype="float64")
        if w_arr.shape != (nlat, nlon):
            raise ValueError("wave_raw shape must match elevation")
        wave_pts = band_points(w_arr, "wave_height_m", rules)
    if wind_raw is None:
        wind_pts = np.full((nlat, nlon), np.nan, dtype="float64")
    else:
        v_arr = np.asarray(wind_raw, dtype="float64")
        if v_arr.shape != (nlat, nlon):
            raise ValueError("wind_raw shape must match elevation")
        wind_pts = band_points(v_arr, "wind_speed_kt", rules)

    # Exact zero-length request: valid water points, no movement needed.
    if slat == elat and slon == elon:
        path = [(slat, slon), (elat, elon)]
        return {
            "ok": True, "path_latlon": path, "distance_km": 0.0,
            "wave_penalty": 0.0, "current_penalty": 0.0, "hazard_penalty": 0.0,
            "total": 0.0, "severe_wave_count": 0, "severe_wind_count": 0,
            "missing_wave_nodes": 0, "missing_wind_nodes": 0,
            "active_zone_count": len(active_zones), "node_count": 0,
        }

    # 4. Connect exact start/end to nearby usable grid centres (clear legs only).
    start_cands = _connection_candidates(
        slat, slon, start_cell, allowed_flat, zone_union_orig, lat_arr, lon_arr,
        lat_edges, lon_edges, elev, nlat, nlon, int(max_connect_cells), int(max_connect_candidates))
    if not start_cands:
        return {"ok": False, "code": "no_start_connection",
                "detail": "No usable water grid cell with a clear connection from the start point was found."}
    end_cands = _connection_candidates(
        elat, elon, end_cell, allowed_flat, zone_union_orig, lat_arr, lon_arr,
        lat_edges, lon_edges, elev, nlat, nlon, int(max_connect_cells), int(max_connect_candidates))
    if not end_cands:
        return {"ok": False, "code": "no_goal_connection",
                "detail": "No usable water grid cell with a clear connection to the end point was found."}

    end_info = {nid: length for nid, length in end_cands}

    wave_eff = np.where(np.isfinite(wave_pts), wave_pts, 0.0).ravel().astype("float64")
    wind_eff = np.where(np.isfinite(wind_pts), wind_pts, 0.0).ravel().astype("float64")
    # Missing nodes contribute 0 points (the tool discloses them and sets
    # status=partial). Gate F applies wave points and wind points separately:
    # wave_penalty = distance * wave_points/100 and hazard_penalty =
    # distance * wind_points/100. For one grid edge caveat: endpoints are
    # taken as the maximum approved points at the two nodes (conservative, and
    # identical to the final breakdown below).
    wave_c = array("d", wave_eff.tolist())
    wind_c = array("d", wind_eff.tolist())
    del wave_eff, wind_eff

    # 5. A* search with straight-line great-circle km heuristic (admissible:
    # every edge costs at least its great-circle length because each factor >= 1).
    h_np = np.asarray(haversine_km(lat_arr[:, None], lon_arr[None, :], elat, elon), dtype="float64").ravel()
    h = array("d", h_np.tolist())
    del h_np
    size = nlat * nlon
    g_score = array("d", [math.inf]) * size
    parent = array("i", [-1]) * size
    closed = bytearray(size)
    allowed_bytes = allowed.ravel().astype(np.uint8).tobytes()
    heap: list[tuple[float, int]] = []
    heappush, heappop = heapq.heappush, heapq.heappop
    for nid, leg_len in start_cands:
        node = int(nid)
        cost = leg_len * (1.0 + (wave_c[node] + wind_c[node]) / 100.0)
        g_score[node] = cost
        parent[node] = -2
        heappush(heap, (cost + h[node], node))

    dx_row, dy_row = _spacing(lat_arr, lon_arr, nlat, nlon)
    dx = array("d", dx_row.tolist())
    dy = array("d", dy_row.tolist())
    best_goal = math.inf
    goal_via = -1
    hypot = math.hypot

    while heap:
        f, node = heappop(heap)
        if f >= best_goal:
            break
        if closed[node]:
            continue
        closed[node] = 1
        g_here = g_score[node]

        # Goal relaxation: from a goal candidate, add the checked end leg.
        end_leg = end_info.get(node)
        if end_leg is not None:
            total = g_here + end_leg * (1.0 + (wave_c[node] + wind_c[node]) / 100.0)
            if total < best_goal:
                best_goal = total
                goal_via = node

        i = node // nlon
        j = node - i * nlon
        w_here = wave_c[node]
        v_here = wind_c[node]
        for di, dj in _MOVES:
            ni, nj = i + di, j + dj
            if ni < 0 or ni >= nlat or nj < 0 or nj >= nlon:
                continue
            nid = ni * nlon + nj
            if not allowed_bytes[nid]:
                continue
            if di != 0 and dj != 0:
                # Do not cut a land/zone corner diagonally.
                if not allowed_bytes[i * nlon + nj] or not allowed_bytes[ni * nlon + j]:
                    continue
                seg_len = hypot(0.5 * (dx[i] + dx[ni]), dy[i if i < ni else ni])
            elif di == 0:
                seg_len = dx[i]
            else:
                seg_len = dy[i if i < ni else ni]
            w_n = wave_c[nid]
            v_n = wind_c[nid]
            edge_factor = 1.0 + ((w_here if w_here >= w_n else w_n)
                                 + (v_here if v_here >= v_n else v_n)) / 100.0
            tentative = g_here + seg_len * edge_factor
            if tentative + 1e-12 < g_score[nid]:
                g_score[nid] = tentative
                parent[nid] = node
                heappush(heap, (tentative + h[nid], nid))

    if goal_via < 0 or not math.isfinite(best_goal):
        return {"ok": False, "code": "unreachable",
                "detail": "No continuous water route free of land and active zones connects the points."}

    # 6. Reconstruct grid node sequence.
    nodes: list[int] = []
    cur = int(goal_via)
    guard = 0
    while True:
        nodes.append(cur)
        p = int(parent[cur])
        if p == -2:
            break
        if p < 0 or p >= size or guard > size:
            return {"ok": False, "code": "internal_path_error",
                    "detail": "The route parent chain was malformed."}
        cur = p
        guard += 1
    nodes.reverse()
    start_node, goal_node = nodes[0], nodes[-1]

    # 7. Final path assembly + exact breakdown. Segment hazard points use the
    # maximum of the approved points at the two ends (conservative); a missing
    # value contributes 0 but is disclosed by the tool via the missing counts.
    from app.engines.distance_engine import great_circle_km, km_to_nm
    path_pts: list[tuple[float, float]] = []
    distance = 0.0
    wave_pen = 0.0
    wind_pen = 0.0

    def add_segment(lat1, lon1, lat2, lon2, wpts, vpts):
        nonlocal distance, wave_pen, wind_pen
        length = great_circle_km(lat1, lon1, lat2, lon2)
        distance += length
        wave_pen += length * wpts / 100.0
        wind_pen += length * vpts / 100.0

    def append_pt(la, lo):
        if not path_pts or (path_pts[-1][0] != la or path_pts[-1][1] != lo):
            path_pts.append((la, lo))

    append_pt(slat, slon)
    # Start leg: exact start -> first grid centre.
    first_i, first_j = divmod(start_node, nlon)
    first_la, first_lo = float(lat_arr[first_i]), float(lon_arr[first_j])
    add_segment(slat, slon, first_la, first_lo, float(wave_c[start_node]), float(wind_c[start_node]))
    append_pt(first_la, first_lo)

    # Internal grid edges.
    for a, b in zip(nodes[:-1], nodes[1:]):
        ai, aj = divmod(a, nlon)
        bi, bj = divmod(b, nlon)
        ala, alo = float(lat_arr[ai]), float(lon_arr[aj])
        bla, blo = float(lat_arr[bi]), float(lon_arr[bj])
        w_pts = float(max(wave_c[a], wave_c[b]))
        v_pts = float(max(wind_c[a], wind_c[b]))
        add_segment(ala, alo, bla, blo, w_pts, v_pts)
        append_pt(bla, blo)

    # End leg: last grid centre -> exact end.
    last_i, last_j = divmod(goal_node, nlon)
    last_la, last_lo = float(lat_arr[last_i]), float(lon_arr[last_j])
    add_segment(last_la, last_lo, elat, elon, float(wave_c[goal_node]), float(wind_c[goal_node]))
    append_pt(elat, elon)
    if len(path_pts) < 2:
        path_pts = [(slat, slon), (elat, elon)]

    # 8. Mandatory final re-check against land and ALL active zones, including
    # every segment and any deduplicated/smoothed output segment.
    for (la1, lo1), (la2, lo2) in zip(path_pts[:-1], path_pts[1:]):
        if _segment_hits_land(la1, lo1, la2, lo2, lat_edges, lon_edges, elev):
            return {"ok": False, "code": "recheck_land",
                    "detail": "The computed path failed the final land re-check and was rejected."}
    if active_zones:
        hits = violating_segments(list(active_zones), path_pts)
        if hits:
            return {"ok": False, "code": "recheck_zone",
                    "detail": "The computed path failed the final active-zone re-check and was rejected."}

    # 9. Severe/missing disclosures along the path nodes.
    severe_wave = 0
    severe_wind = 0
    missing_wave = 0
    missing_wind = 0
    for node in nodes:
        w = wave_pts.ravel()[node]
        v = wind_pts.ravel()[node]
        if not np.isfinite(w):
            missing_wave += 1
        elif float(w) >= severe_min:
            severe_wave += 1
        if not np.isfinite(v):
            missing_wind += 1
        elif float(v) >= severe_min:
            severe_wind += 1

    return {
        "ok": True,
        "path_latlon": path_pts,
        "distance_km": float(distance),
        "distance_nm": float(km_to_nm(distance)),
        "wave_penalty": float(wave_pen),
        "current_penalty": 0.0,
        "hazard_penalty": float(wind_pen),
        "total": float(distance + wave_pen + wind_pen),
        "severe_wave_count": int(severe_wave),
        "severe_wind_count": int(severe_wind),
        "missing_wave_nodes": int(missing_wave),
        "missing_wind_nodes": int(missing_wind),
        "active_zone_count": len(list(active_zones)),
        "node_count": len(nodes),
    }
