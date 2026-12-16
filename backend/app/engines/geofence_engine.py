"""Geofence engine: is a point or a route inside a restricted / protected zone?
Pure and deterministic. Zones come from data/geofences/zones.geojson; each zone carries its official source.
A point ON a zone's edge counts as inside (the safe side)."""
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from shapely.geometry import LineString, Point, shape

_CACHE: dict = {}


@dataclass(frozen=True)
class Zone:
    zone_id: str
    name: str
    zone_type: str                   # restricted | eez_boundary | protected_area | port_limit | other_official
    authority: str
    source_url: str | None
    geometry: object                 # shapely geometry, lon/lat
    season: tuple | None = None      # ((month, day), (month, day)) recurring every year, both days inclusive
    verified: bool = True            # False = approximate boundary, say so to the user
    applies_to: str | None = None    # e.g. "mechanised and motorised vessels"


def load_zones(path: Path) -> list[Zone]:
    if not path.exists():
        return []
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CACHE:
        raw = json.loads(path.read_text(encoding="utf-8"))
        zones = []
        for f in raw.get("features", []):
            p = f["properties"]
            season = None
            if p.get("season"):
                a, b = p["season"]["start"], p["season"]["end"]            # "MM-DD"
                season = ((int(a[:2]), int(a[3:])), (int(b[:2]), int(b[3:])))
            zones.append(Zone(p["zone_id"], p["name"], p["zone_type"], p["authority"], p.get("source_url"),
                              shape(f["geometry"]), season, bool(p.get("verified", True)), p.get("applies_to")))
        _CACHE[key] = zones
    return _CACHE[key]


def season_active(season: tuple, when: date) -> bool:
    start, end = season
    md = (when.month, when.day)
    return start <= md <= end if start <= end else (md >= start or md <= end)      # also handles Nov-Feb style


def split_by_time(zones: list[Zone], when: datetime | None) -> tuple[list[Zone], list[Zone]]:
    """(zones to test now, seasonal zones that could not be judged because no time was given)."""
    active, unjudged = [], []
    for z in zones:
        if z.season is None:
            active.append(z)
        elif when is None:
            unjudged.append(z)
        elif season_active(z.season, when.date()):
            active.append(z)
    return active, unjudged


def zones_at_point(zones: list[Zone], lat: float, lon: float) -> list[Zone]:
    pt = Point(lon, lat)
    return [z for z in zones if z.geometry.intersects(pt)]


def violating_segments(zones: list[Zone], path: list[tuple[float, float]]) -> list[tuple[int, int, Zone]]:
    """path = [(lat, lon), ...]. One entry per (segment, zone) pair where the segment touches the zone."""
    hits = []
    for i in range(len(path) - 1):
        seg = LineString([(path[i][1], path[i][0]), (path[i + 1][1], path[i + 1][0])])
        for z in zones:
            if z.geometry.intersects(seg):
                hits.append((i, i + 1, z))
    return hits
