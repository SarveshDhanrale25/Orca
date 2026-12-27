"""Verify `data/geofences/zones.geojson` against the curated official sources.

What it checks
    1. File/shape: FeatureCollection of valid closed Polygon rings with finite
       lon/lat numbers, within valid coordinate ranges.
    2. Required properties: zone_id, name, zone_type (KNOWN_ZONE_TYPES),
       authority, source_url (https) and a boolean verified; unique zone_ids.
    3. Composition: exactly the expected zone ids built from the source files
       in `data/geofences/sources/` (1 Malvan approximate box + 3 Goa 2022
       no-fishing areas + 124 derived 500 m platform circles for the in-region
       Table A points).
    4. `verified:false` allowlist (Gate D user decisions): ONLY the existing
       approximate Malvan box and the derived platform circles may be
       unverified. Every other zone (the 3 Goa areas) must be verified:true.
    5. Region: official zones lie fully inside REGION_BBOX; platform circles
       have their source point inside REGION_BBOX and (because a 500 m buffer
       can cross the region edge) every vertex is within 500 m of the box.
    6. Goa areas: exact official vertices (degrees + decimal minutes converted
       to 7-decimal degrees), source URL/authority/applies_to, no season, and
       geodesic area matching the rectangle defined by the official schedule
       (the order states no numeric area) within AREA_REL_TOL.
    7. Platform circles: each is a 48-vertex polygon around the official WGS-84
       Table A point, every vertex 500 m from that point within
       RADIUS_TOL_KM, area within AREA_REL_TOL of the ideal pi*(0.5 km)^2
       circle, and the props disclose derived geometry, para 3 exceptions
       and that the list may be incomplete.
    8. Malvan: still the existing approximate marked box (`verified:false`);
       its area is deliberately NOT compared with the 29.122 km2 stated in
       the 1987 notification because that mismatch is why it is approximate.

Why it exists
    Gate D requires official/real geometry only and a script that proves the
    committed zone file still matches the official sources. Run after
    `scripts/build_zones.py` and in the normal quality gate.

Sources / datum (see docs/agent_reports/T7.md)
    - Goa order DF/ENF/FSHNG-ZNE-NOTI/2022 dated 12 Dec 2022, Gazette Series I
      No. 37 dated 15 Dec 2022, pp. 1191-1192 (printed degrees + decimal
      minutes, 0.01'; datum not stated, stored WGS-84 per README rule 4).
    - S.O. 135(E) dated 13 Jan 2009 as amended by S.O. 2565(E) dated 12 Jun
      2025, Table A (WGS-84), legal buffer 500 m.
    - Malvan 1987 notification (existing approximate box only).

Usage (from the repo root):
    python scripts/verify_zones.py
    python scripts/verify_zones.py path/to/zones.geojson
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from shapely.geometry import Point, shape                 # noqa: E402

from app.catalog.source_registry import REGION_BBOX       # noqa: E402
from app.engines.distance_engine import (                 # noqa: E402
    destination_point,
    great_circle_km,
)
from app.processing.point_extractor import EARTH_RADIUS_KM  # noqa: E402

SOURCES_DIR = ROOT / "data" / "geofences" / "sources"
DEFAULT_ZONES = ROOT / "data" / "geofences" / "zones.geojson"

# Mirrors the zone_type values documented in data/geofences/README.md and
# backend/app/engines/geofence_engine.py.
KNOWN_ZONE_TYPES = frozenset({
    "restricted", "eez_boundary", "protected_area", "port_limit", "other_official",
})

# S.O. 135(E) 2009 as amended by S.O. 2565(E) 2025: up to five hundred metres
# from the listed installation/structure/platform. 0.5 km = 500 m.
PLATFORM_RADIUS_KM = 0.5
# Derivation choice in scripts/build_zones.py (48 vertices). Tolerance 2 m
# covers 7-decimal coordinate rounding (~1 cm) plus chord geometry; the chord
# sagitta for 48 vertices is 0.5*(1-cos(3.75 deg)) km ~= 1.07 m.
RADIUS_TOL_KM = 0.002
# Area tolerance 0.5%: an inscribed 48-gon is ~0.285% below the ideal circle;
# Goa 7-decimal rounding changes area by far less. Documented in README.
AREA_REL_TOL = 0.005
# Stored coordinates are rounded to 7 decimals (~1 cm); compare with official
# converted degrees at 1e-7 deg (~1.1 cm).
COORD_TOL_DEG = 1e-7
# Max distance a 500 m platform circle around an in-region point may extend
# past REGION_BBOX (the buffer radius itself, plus the radius tolerance).
BBOX_BUFFER_TOL_KM = PLATFORM_RADIUS_KM + RADIUS_TOL_KM

REQUIRED_PROPS = ("zone_id", "name", "zone_type", "authority", "source_url", "verified")
PLATFORM_ZONE_PREFIX = "moe_platform_500m_"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _unit_vector(lat: float, lon: float) -> tuple[float, float, float]:
    phi, lam = math.radians(lat), math.radians(lon)
    c = math.cos(phi)
    return c * math.cos(lam), c * math.sin(lam), math.sin(phi)


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def spherical_polygon_area_km2(ring_lon_lat: list[list[float]]) -> float:
    """Geodesic polygon area on the sphere used by distance_engine (km^2).

    Triangulates the ring from its first vertex with signed spherical excess:
    for unit vectors a,b,c the signed area is
        2 * atan2(a.(b x c), 1 + a.b + b.c + c.a).
    Summing signed triangles then taking abs keeps the result independent of
    ring winding. Exact enough for small zones (<~1 km2).
    """
    pts = ring_lon_lat[:-1] if ring_lon_lat[0] == ring_lon_lat[-1] else ring_lon_lat
    if len(pts) < 3:
        return 0.0
    vecs = [_unit_vector(lat, lon) for lon, lat in pts]
    a = vecs[0]
    total = 0.0
    for i in range(1, len(vecs) - 1):
        b, c = vecs[i], vecs[i + 1]
        det = _dot(a, _cross(b, c))
        denom = 1.0 + _dot(a, b) + _dot(b, c) + _dot(c, a)
        total += 2.0 * math.atan2(det, denom)
    return abs(total) * EARTH_RADIUS_KM * EARTH_RADIUS_KM


def _slug(text: str) -> str:
    out, prev_sep = [], False
    for ch in text.lower():
        if ch.isalnum() and ord(ch) < 128:
            out.append(ch)
            prev_sep = False
        elif not prev_sep:
            out.append("_")
            prev_sep = True
    return "".join(out).strip("_")


def _expected_from_sources(sources_dir: Path) -> dict:
    """Expected zone metadata keyed by zone_id, derived from official sources."""
    goa = _load(sources_dir / "ga_no_fishing_2022.json")
    table = _load(sources_dir / "so2565e_2025_table_a.json")
    malvan = _load(sources_dir / "mh_malvan_marine_sanctuary_approx.json")
    expected: dict[str, dict] = {}
    malvan_zone = malvan["zone"]
    expected[malvan_zone["properties"]["zone_id"]] = {
        "kind": "malvan", "properties": malvan_zone["properties"],
        "ring": malvan_zone["geometry"]["coordinates"][0],
    }
    for zone in goa["zones"]:
        ring = []
        for v in zone["vertices"]:
            ring.append([round(v["lon_deg"] + v["lon_min"] / 60.0, 7),
                         round(v["lat_deg"] + v["lat_min"] / 60.0, 7)])
        ring.append(ring[0])
        # Exact (unrounded) official rectangle for area comparison.
        exact = [[v["lon_deg"] + v["lon_min"] / 60.0,
                  v["lat_deg"] + v["lat_min"] / 60.0] for v in zone["vertices"]]
        exact.append(exact[0])
        expected[zone["zone_id"]] = {
            "kind": "goa", "properties": {
                "zone_type": "restricted", "authority": goa["authority"],
                "source_url": goa["source_url"], "verified": True,
                "applies_to": goa["applies_to"],
            },
            "ring": ring, "exact_ring": exact,
        }
    min_lon, min_lat, max_lon, max_lat = REGION_BBOX
    for entry in table["entries"]:
        lat, lon = entry.get("lat"), entry.get("lon")
        if lat is None or lon is None:
            continue
        if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            continue
        zone_id = f"{PLATFORM_ZONE_PREFIX}{entry['row']:03d}_{_slug(entry['name'])}"
        ring = []
        for i in range(48):                      # matches build_zones.CIRCLE_VERTICES
            bearing = 360.0 * i / 48
            plat, plon = destination_point(lat, lon, bearing, PLATFORM_RADIUS_KM)
            ring.append([round(plon, 7), round(plat, 7)])
        ring.append(ring[0])
        expected[zone_id] = {
            "kind": "platform", "center": (lat, lon), "entry": entry,
            "properties": {
                "zone_type": "restricted",
                "authority": ("Ministry of External Affairs, Government of India "
                              "(S.O. 135(E) 2009 as amended by S.O. 2565(E) 2025)"),
                "source_url": "https://egazette.gov.in/WriteReadData/2025/263760.pdf",
                "verified": False,
                "applies_to": ("entry/passage of ships including fishing vessels; "
                               "para 3 exceptions apply (cable/pipeline repair, installation "
                               "services/inspection/transport, navigation safety, saving life/property); "
                               "list may be incomplete (2009 original Table not represented); "
                               "derived 500 m geodesic buffer from WGS-84 Table A point, not the "
                               "official surveyed boundary"),
            },
            "ring": ring,
        }
    return expected


def _dist_to_bbox_km(lat: float, lon: float) -> float:
    """Distance (km) from a point to REGION_BBOX; 0 when inside the box."""
    min_lon, min_lat, max_lon, max_lat = REGION_BBOX
    if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
        return 0.0
    if lat < min_lat:
        lon = min(max(lon, min_lon), max_lon)
        return great_circle_km(lat, lon, min_lat, lon)
    if lat > max_lat:
        lon = min(max(lon, min_lon), max_lon)
        return great_circle_km(lat, lon, max_lat, lon)
    if lon < min_lon:
        lat = min(max(lat, min_lat), max_lat)
        return great_circle_km(lat, lon, lat, min_lon)
    if lon > max_lon:
        lat = min(max(lat, min_lat), max_lat)
        return great_circle_km(lat, lon, lat, max_lon)
    return 0.0


def _finite_num(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(float(value)))


def verify_zones(doc: dict, sources_dir: Path = SOURCES_DIR) -> list[str]:
    """Return a list of human-readable validation errors ([] = pass)."""
    errors: list[str] = []
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection" \
            or not isinstance(doc.get("features"), list):
        return ["zones file is not a GeoJSON FeatureCollection with a features list"]
    expected = _expected_from_sources(sources_dir)
    seen_ids: set[str] = set()
    features_by_id: dict[str, dict] = {}
    min_lon, min_lat, max_lon, max_lat = REGION_BBOX

    for idx, feature in enumerate(doc["features"]):
        if not isinstance(feature, dict) or feature.get("type") != "Feature" \
                or not isinstance(feature.get("geometry"), dict) \
                or not isinstance(feature.get("properties"), dict):
            errors.append(f"feature[{idx}] is not a GeoJSON Feature with geometry + properties")
            continue
        props = feature["properties"]
        zone_id = props.get("zone_id", f"feature[{idx}]")
        missing = [k for k in REQUIRED_PROPS if k not in props]
        if missing:
            errors.append(f"{zone_id}: missing required property(ies): {', '.join(missing)}")
        if not isinstance(props.get("zone_id"), str) or not props.get("zone_id", "").strip():
            errors.append(f"feature[{idx}]: zone_id must be a non-empty string")
        elif zone_id in seen_ids:
            errors.append(f"{zone_id}: duplicate zone_id")
        else:
            seen_ids.add(zone_id)
            features_by_id[zone_id] = feature
        if not isinstance(props.get("name"), str) or not props.get("name", "").strip():
            errors.append(f"{zone_id}: name must be a non-empty string")
        if props.get("zone_type") not in KNOWN_ZONE_TYPES:
            errors.append(f"{zone_id}: invalid zone_type {props.get('zone_type')!r}")
        if not isinstance(props.get("authority"), str) or not props.get("authority", "").strip():
            errors.append(f"{zone_id}: authority must be a non-empty string")
        url = props.get("source_url")
        if not isinstance(url, str) or not url.startswith("https://"):
            errors.append(f"{zone_id}: source_url must be an https URL")
        if not isinstance(props.get("verified"), bool):
            errors.append(f"{zone_id}: verified must be a boolean")
        if "applies_to" in props and not isinstance(props["applies_to"], str):
            errors.append(f"{zone_id}: applies_to must be a string when present")

        geom_raw = feature["geometry"]
        if geom_raw.get("type") != "Polygon":
            errors.append(f"{zone_id}: geometry must be Polygon")
            continue
        rings = geom_raw.get("coordinates")
        if not isinstance(rings, list) or len(rings) != 1 or not isinstance(rings[0], list):
            errors.append(f"{zone_id}: polygon must have exactly one outer ring")
            continue
        ring = rings[0]
        if len(ring) < 4:
            errors.append(f"{zone_id}: ring needs at least 4 positions")
            continue
        if ring[0] != ring[-1]:
            errors.append(f"{zone_id}: ring is not closed (first != last position)")
        bad_coord = False
        for pos in ring:
            if not (isinstance(pos, list) and len(pos) == 2
                    and _finite_num(pos[0]) and _finite_num(pos[1])):
                errors.append(f"{zone_id}: ring position is not a [lon, lat] number pair")
                bad_coord = True
                break
            lon, lat = float(pos[0]), float(pos[1])
            if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                errors.append(f"{zone_id}: coordinate out of range ({lon}, {lat})")
                bad_coord = True
                break
        if bad_coord:
            continue
        try:
            geom = shape(geom_raw)
        except Exception as exc:                 # malformed geometry object
            errors.append(f"{zone_id}: geometry could not be parsed ({type(exc).__name__})")
            continue
        if geom.geom_type != "Polygon" or not geom.is_valid or geom.is_empty:
            errors.append(f"{zone_id}: polygon geometry is invalid or empty")

    # Composition: exact expected set of zones from the sources.
    expected_ids = set(expected)
    actual_ids = set(features_by_id)
    for missing_id in sorted(expected_ids - actual_ids):
        errors.append(f"MISSING zone from sources: {missing_id}")
    for extra_id in sorted(actual_ids - expected_ids):
        errors.append(f"UNEXPECTED zone not in sources/approved list: {extra_id}")
    if len(doc["features"]) != len(expected):
        errors.append(f"expected {len(expected)} zones, found {len(doc['features'])}")

    # verified:false allowlist (Gate D user decisions).
    unverified_allowlist = {
        zid for zid, exp in expected.items() if exp["kind"] in ("malvan", "platform")
    }
    for zone_id, feature in features_by_id.items():
        verified = feature["properties"].get("verified")
        if verified is False and zone_id not in unverified_allowlist:
            errors.append(f"{zone_id}: verified:false is not approved for this zone")
        if verified is True and zone_id in unverified_allowlist:
            errors.append(f"{zone_id}: must remain verified:false (approximate/derived geometry)")

    # Per-zone checks against the official source metadata and geometry/area.
    for zone_id, exp in expected.items():
        feature = features_by_id.get(zone_id)
        if feature is None:
            continue
        props = feature["properties"]
        for key, want in exp["properties"].items():
            if props.get(key) != want:
                errors.append(f"{zone_id}: property {key!r} is {props.get(key)!r}, expected {want!r}")
        geom_raw = feature.get("geometry")
        rings = geom_raw.get("coordinates") if isinstance(geom_raw, dict) else None
        if not (isinstance(geom_raw, dict) and geom_raw.get("type") == "Polygon"
                and isinstance(rings, list) and len(rings) == 1
                and isinstance(rings[0], list) and len(rings[0]) >= 4
                and all(isinstance(p, list) and len(p) == 2
                        and _finite_num(p[0]) and _finite_num(p[1]) for p in rings[0])):
            continue                                  # geometry error already recorded above
        ring = rings[0]
        kind = exp["kind"]
        if kind == "malvan":
            # Approximate box: must match the retained source box; area is
            # intentionally NOT compared to the 29.122 km2 official figure.
            if ring != exp["ring"]:
                errors.append(f"{zone_id}: approximate Malvan box differs from its source record")
            for lon, lat in ring:
                if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
                    errors.append(f"{zone_id}: vertex ({lon}, {lat}) is outside REGION_BBOX")
            continue
        if kind == "goa":
            if "season" in props:
                errors.append(f"{zone_id}: 2022 Goa order states no season/expiry; season must be absent")
            if len(ring) != 5:
                errors.append(f"{zone_id}: expected 4 official vertices + closure, found {len(ring)} positions")
            else:
                for i, (got, want) in enumerate(zip(ring[:4], exp["ring"][:4])):
                    if (abs(got[0] - want[0]) > COORD_TOL_DEG
                            or abs(got[1] - want[1]) > COORD_TOL_DEG):
                        errors.append(f"{zone_id}: vertex {i} {got} != official {want}")
            for lon, lat in ring:
                if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
                    errors.append(f"{zone_id}: vertex ({lon}, {lat}) is outside REGION_BBOX")
            expected_area = spherical_polygon_area_km2(exp["exact_ring"])
            actual_area = spherical_polygon_area_km2(ring)
            rel = abs(actual_area - expected_area) / expected_area
            if rel > AREA_REL_TOL:
                errors.append(f"{zone_id}: area {actual_area:.6f} km2 differs from official-schedule "
                              f"rectangle {expected_area:.6f} km2 by {rel:.4%} (> {AREA_REL_TOL:.1%})")
            continue
        # kind == "platform" (derived 500 m geodesic circle, Gate D2 Option B)
        if len(ring) != 48 + 1:
            errors.append(f"{zone_id}: expected 48 vertices + closure, found {len(ring)} positions")
        center_lat, center_lon = exp["center"]
        if not (min_lat <= center_lat <= max_lat and min_lon <= center_lon <= max_lon):
            errors.append(f"{zone_id}: Table A source point is outside REGION_BBOX")
        for lon, lat in ring:
            dist = great_circle_km(center_lat, center_lon, lat, lon)
            if abs(dist - PLATFORM_RADIUS_KM) > RADIUS_TOL_KM:
                errors.append(f"{zone_id}: vertex is {dist:.4f} km from the Table A point "
                              f"(expected {PLATFORM_RADIUS_KM} km +/- {RADIUS_TOL_KM} km)")
                break
            if _dist_to_bbox_km(lat, lon) > BBOX_BUFFER_TOL_KM:
                errors.append(f"{zone_id}: vertex ({lon}, {lat}) extends beyond REGION_BBOX "
                              f"by more than the approved 500 m derived-buffer margin")
                break
        ideal_area = math.pi * PLATFORM_RADIUS_KM * PLATFORM_RADIUS_KM
        actual_area = spherical_polygon_area_km2(ring)
        rel = abs(actual_area - ideal_area) / ideal_area
        if rel > AREA_REL_TOL:
            errors.append(f"{zone_id}: area {actual_area:.6f} km2 differs from pi*(0.5 km)^2 "
                          f"{ideal_area:.6f} km2 by {rel:.4%} (> {AREA_REL_TOL:.1%})")
        try:
            if not shape(feature["geometry"]).contains(Point(center_lon, center_lat)):
                errors.append(f"{zone_id}: center Table A point is not inside its circle polygon")
        except Exception:
            pass
        entry = exp["entry"]
        if entry["name"] not in props.get("name", "") or str(entry["row"]) not in props.get("name", ""):
            errors.append(f"{zone_id}: name must identify Table A row {entry['row']} ({entry['name']})")
        applies = props.get("applies_to", "")
        for required_phrase in ("para 3 exceptions", "may be incomplete", "derived 500 m"):
            if required_phrase not in applies:
                errors.append(f"{zone_id}: applies_to must disclose {required_phrase!r}")
    return errors


def verify_file(path: Path = DEFAULT_ZONES, sources_dir: Path = SOURCES_DIR) -> list[str]:
    if not path.exists():
        return [f"zone file not found: {path}"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"zone file is not valid JSON: {exc}"]
    return verify_zones(doc, sources_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", nargs="?", default=str(DEFAULT_ZONES),
                        help="zones GeoJSON to verify (default: data/geofences/zones.geojson)")
    args = parser.parse_args(argv)
    errors = verify_file(Path(args.path))
    if errors:
        for err in errors:
            print(f"FAIL: {err}")
        print(f"FAILED: {len(errors)} error(s) in {args.path}")
        return 1
    doc = json.loads(Path(args.path).read_text(encoding="utf-8"))
    by_kind = {"goa": 0, "platform": 0, "malvan": 0}
    for feature in doc["features"]:
        zid = feature["properties"]["zone_id"]
        if zid.startswith("ga_no_fishing_"):
            by_kind["goa"] += 1
        elif zid.startswith(PLATFORM_ZONE_PREFIX):
            by_kind["platform"] += 1
        else:
            by_kind["malvan"] += 1
    print(f"OK: {len(doc['features'])} zones verified "
          f"({by_kind['malvan']} approximate Malvan, {by_kind['goa']} official Goa, "
          f"{by_kind['platform']} derived platform 500 m circles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
