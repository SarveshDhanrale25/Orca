from datetime import datetime

from app.config import settings
from app.connectors.base_connector import build_evidence
from app.engines.geofence_engine import load_zones, split_by_time, violating_segments, zones_at_point
from app.processing.normaliser import IST, parse_ist
from app.tools.common import envelope, log

_ZONES_FILE = "geofences/zones.geojson"


def _zone_json(z) -> dict:
    return {"zone_id": z.zone_id, "name": z.name, "zone_type": z.zone_type, "authority": z.authority,
            "source_url": z.source_url}


def _evidence(path, lat, lon, when, n_zones) -> dict:
    fetched = datetime.fromtimestamp(path.stat().st_mtime, tz=IST)
    return build_evidence(
        ev_id="ev_geofence_registry", source_id="geofence_registry", dataset_id="data/geofences/zones.geojson",
        url=None, data_kind="static", variables=["restricted_zones"], lat=lat, lon=lon,
        valid_at=when or datetime.now(IST), fetched_at=fetched, resolution_km=None, is_fixture=False,
        snapped_km=None, snapped=False, time_offset_min=0, step_min=60, static=True,
        reason=f"Curated list of {n_zones} official zone(s); each zone keeps its own source.")


def _run(function: str, inputs: dict, pts: list, time, as_path: bool) -> dict:
    when = None
    if time is not None:
        try:
            when = parse_ist(time)
        except (TypeError, ValueError) as e:
            return envelope(function, "error", inputs, [], f"Invalid input: {e}", inside_restricted=None, zones=[],
                            violating_segments=[])
    try:
        path_file = settings.data_dir / _ZONES_FILE
        zones = load_zones(path_file)
        if not zones:
            return envelope(function, "insufficient_data", inputs, [],
                            "No geofence zones are loaded, so restricted areas could not be checked.",
                            ["An empty result here does NOT mean the area is unrestricted."],
                            inside_restricted=None, zones=[], violating_segments=[])
        active, unjudged = split_by_time(zones, when)
        limits = [f"Seasonal rule '{z.name}' ({z.season[0][0]:02d}-{z.season[0][1]:02d} to "
                  f"{z.season[1][0]:02d}-{z.season[1][1]:02d}) was not checked because no time was given."
                  for z in unjudged]
        if as_path:
            hits = violating_segments(active, pts)
            found = {h[2].zone_id: h[2] for h in hits}
            segs = [{"from_index": a, "to_index": b, "zone_id": z.zone_id} for a, b, z in hits]
        else:
            found = {z.zone_id: z for z in zones_at_point(active, *pts[0])}
            segs = []
        limits += [f"Zone '{z.name}' has an approximate, unverified boundary." for z in found.values()
                   if not z.verified]
        limits += [f"Zone '{z.name}' applies to: {z.applies_to}." for z in found.values() if z.applies_to]
        status = "partial" if unjudged else "ok"
        reason = (f"Inside or crossing {len(found)} restricted zone(s)." if found
                  else "No restricted zone found for this point/route among the loaded zones.")
        ev = _evidence(path_file, pts[0][0], pts[0][1], when, len(zones))
        return envelope(function, status, inputs, [ev], reason, limits,
                        inside_restricted=bool(found), zones=[_zone_json(z) for z in found.values()],
                        violating_segments=segs)
    except Exception as e:
        log.exception("%s failed", function)
        return envelope(function, "error", inputs, [], f"Geofence data could not be read ({type(e).__name__}).",
                        inside_restricted=None, zones=[], violating_segments=[])


def check_geofence(lat=None, lon=None, time=None, **_) -> dict:
    inputs = {"lat": lat, "lon": lon, **({"time": time} if time else {})}
    try:
        la, lo = float(lat), float(lon)
        if not (-90 <= la <= 90 and -180 <= lo <= 180):
            raise ValueError("lat/lon are outside valid ranges")
    except (TypeError, ValueError) as e:
        return envelope("check_geofence", "error", inputs, [], f"Invalid input: {e}.", inside_restricted=None,
                        zones=[], violating_segments=[])
    return _run("check_geofence", inputs, [(la, lo)], time, False)


def check_route_geofence(path=None, time=None, **_) -> dict:
    inputs = {"path": path, **({"time": time} if time else {})}
    try:
        pts = [(float(p["lat"]), float(p["lon"])) for p in path]
        if len(pts) < 2 or any(not (-90 <= a <= 90 and -180 <= b <= 180) for a, b in pts):
            raise ValueError("a route needs at least 2 valid points")
    except (TypeError, ValueError, KeyError) as e:
        return envelope("check_route_geofence", "error", inputs, [], f"Invalid input: {e}.", inside_restricted=None,
                        zones=[], violating_segments=[])
    return _run("check_route_geofence", inputs, pts, time, True)
