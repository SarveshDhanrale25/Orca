"""Pick values for one lat/lon from a grid. Land / NaN cells snap to the nearest ocean cell."""
from dataclasses import dataclass
from datetime import datetime

import numpy as np

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km. Works with numpy arrays."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dlmb = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    # Clamp round-off: near-antipodal points can give a = 1 + 1e-16, which
    # would make arcsin NaN instead of the correct half-circumference pi*R.
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def nearest_time(times: list[datetime], target: datetime, tolerance_min: float):
    """Index of the time closest to target, plus the offset in minutes (signed: data - target).
    None if nothing is within tolerance."""
    if not times:
        return None
    offsets = [(t - target).total_seconds() / 60.0 for t in times]
    i = int(np.argmin([abs(o) for o in offsets]))
    return (i, offsets[i]) if abs(offsets[i]) <= tolerance_min else None


@dataclass
class PointSample:
    values: dict
    lat: float                 # latitude of the cell actually used
    lon: float
    distance_km: float         # from the requested point to the cell used
    snapped: bool              # True if the nearest cell was land/NaN and a farther ocean cell was used


def sample_point(lats, lons, fields: dict, lat: float, lon: float, max_km: float) -> PointSample | None:
    """fields: name -> 2D array (lat, lon). All fields must be valid in the cell used.
    Returns None if the point is outside the grid or no ocean cell lies within max_km."""
    lats = np.asarray(lats, dtype="float64")
    lons = np.asarray(lons, dtype="float64")
    dist = haversine_km(lat, lon, lats[:, None], lons[None, :])
    nearest_any = np.unravel_index(int(np.argmin(dist)), dist.shape)
    if dist[nearest_any] > max_km:                       # outside the grid
        return None
    valid = np.ones(dist.shape, dtype=bool)
    for arr in fields.values():
        valid &= ~np.isnan(np.asarray(arr, dtype="float64"))
    d_valid = np.where(valid, dist, np.inf)
    idx = np.unravel_index(int(np.argmin(d_valid)), d_valid.shape)
    if not np.isfinite(d_valid[idx]) or d_valid[idx] > max_km:
        return None
    return PointSample(
        values={k: float(np.asarray(v)[idx]) for k, v in fields.items()},
        lat=float(lats[idx[0]]), lon=float(lons[idx[1]]),
        distance_km=float(d_valid[idx]), snapped=bool(idx != nearest_any),
    )
