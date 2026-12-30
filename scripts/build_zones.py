"""Build `data/geofences/zones.geojson` from the curated official source coordinates.

What it does
    Reads the source coordinate files in `data/geofences/sources/` and writes
    the zone file the geofence engine reads:
      - 3 Goa 2022 no-fishing polygons (official scheduled vertices, WGS-84
        storage as documented below; `verified: true`);
      - 124 derived 500 m geodesic circles around the in-region WGS-84 points
        of Table A in S.O. 2565(E) 2025 (`verified: false`, user-approved
        Gate D2 Option B);
      - the existing approximate Malvan Marine Sanctuary box (`verified: false`).
    Deterministic: same sources give byte-identical output. `--check` verifies
    that the committed `data/geofences/zones.geojson` matches the sources.

Why it exists
    Gate D rule: never digitize by eye. Every polygon is generated from the
    official printed coordinates by code, and the datum/derivation is stated.

Sources (checked 26 Dec 2026; see docs/agent_reports/T7.md)
    - Goa: Order DF/ENF/FSHNG-ZNE-NOTI/2022 dated 12 Dec 2022, Official Gazette
      Series I No. 37 dated 15 Dec 2022, pp. 1191-1192:
      https://fisheries.goa.gov.in/wp-content/uploads/2026/02/No-fishing-Zone-dated-15-12-2022.pdf
      Order prints degrees + decimal minutes (0.01'); datum is not stated in
      the order, stored as WGS-84 per data/geofences/README.md rule 4.
    - Offshore installations: S.O. 135(E) dated 13 Jan 2009 as amended by
      S.O. 2565(E) dated 12 Jun 2025 (Table A, WGS-84, 172 points):
      https://egazette.gov.in/WriteReadData/2025/263760.pdf
      The 2009 original Table (numbered 1-247, Shore Datum Everest 1830, OCR
      unusable) is NOT represented. Only the 124 Table A points whose latitude
      and longitude fall inside REGION_BBOX are used. The gazette gives point
      coordinates and a legal distance of up to 500 m, not boundary polygons;
      circles are therefore a derived approximation, flagged verified:false.
    - Malvan: existing approximate box kept unchanged (official boundary file
      still missing).

Usage (from the repo root):
    python scripts/build_zones.py
    python scripts/build_zones.py --check
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.catalog.source_registry import REGION_BBOX          # noqa: E402
from app.engines.distance_engine import destination_point    # noqa: E402

SOURCES_DIR = ROOT / "data" / "geofences" / "sources"
ZONES_FILE = ROOT / "data" / "geofences" / "zones.geojson"

# S.O. 135(E) 13 Jan 2009 as amended by S.O. 2565(E) 12 Jun 2025: the
# designated area extends up to five hundred meters from the listed
# installation, structure or platform. 0.5 km = 500 m exactly.
PLATFORM_BUFFER_KM = 0.5
PLATFORM_SOURCE_URL = "https://egazette.gov.in/WriteReadData/2025/263760.pdf"
PLATFORM_AUTHORITY = ("Ministry of External Affairs, Government of India "
                      "(S.O. 135(E) 2009 as amended by S.O. 2565(E) 2025)")
# Derivation choice, not a legal number: 48 vertices gives 7.5 degree steps,
# chord sagitta 0.5*(1-cos(3.75 deg)) km ~= 1.07 m and area 0.29% below the
# ideal circle; verify_zones.py checks vertices at 500 m and area tolerance.
CIRCLE_VERTICES = 48
# 7 decimal degrees is ~1 cm at this latitude, below the printed coordinate
# precision (Goa 0.01 arc-minute ~= 18 m; Table A worst whole arc-second ~= 31 m).
COORD_DECIMALS = 7

GOA_APPLIES_TO = ("all fishing vessels (fishing by any means and anchoring; "
                  "Order DF/ENF/FSHNG-ZNE-NOTI/2022)")
PLATFORM_APPLIES_TO = ("entry/passage of ships including fishing vessels; "
                       "para 3 exceptions apply (cable/pipeline repair, installation "
                       "services/inspection/transport, navigation safety, saving life/property); "
                       "list may be incomplete (2009 original Table not represented); "
                       "derived 500 m geodesic buffer from WGS-84 Table A point, not the "
                       "official surveyed boundary")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _round(value: float) -> float:
    return round(float(value), COORD_DECIMALS)


def _slug(text: str) -> str:
    """Lowercase ASCII id fragment: letters/digits kept, other runs -> '_'."""
    out = []
    prev_sep = False
    for ch in text.lower():
        if ch.isalnum() and ord(ch) < 128:
            out.append(ch)
            prev_sep = False
        elif not prev_sep:
            out.append("_")
            prev_sep = True
    return "".join(out).strip("_")


def _feature(zone_id: str, name: str, zone_type: str, authority: str,
             source_url: str, verified: bool, ring_lon_lat: list[list[float]],
             applies_to: str | None = None) -> dict:
    props = {
        "zone_id": zone_id,
        "name": name,
        "zone_type": zone_type,
        "authority": authority,
        "source_url": source_url,
        "verified": verified,
    }
    if applies_to:
        props["applies_to"] = applies_to
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring_lon_lat]},
        "properties": props,
    }


def goa_features() -> list[dict]:
    """The 3 Goa no-fishing rectangles from the official scheduled vertices."""
    src = _load_json(SOURCES_DIR / "ga_no_fishing_2022.json")
    features = []
    for zone in src["zones"]:
        ring = []
        for v in zone["vertices"]:
            # Printed coordinates are degrees + decimal minutes: D + M/60
            # (order schedule, pp. 1191-1192).
            lat = _round(v["lat_deg"] + v["lat_min"] / 60.0)
            lon = _round(v["lon_deg"] + v["lon_min"] / 60.0)
            ring.append([lon, lat])
        ring.append(ring[0])                         # closed linear ring
        features.append(_feature(
            zone["zone_id"], zone["name"], "restricted", src["authority"],
            src["source_url"], True, ring, src["applies_to"]))
    return features


def platform_features() -> list[dict]:
    """Derived 500 m geodesic circles around in-region Table A points."""
    src = _load_json(SOURCES_DIR / "so2565e_2025_table_a.json")
    min_lon, min_lat, max_lon, max_lat = REGION_BBOX
    features = []
    for entry in src["entries"]:
        lat, lon = entry.get("lat"), entry.get("lon")
        # Only official points inside the ORCA working region are used
        # (REGION_BBOX in backend/app/catalog/source_registry.py).
        if lat is None or lon is None or not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            continue
        ring = []
        for i in range(CIRCLE_VERTICES):
            bearing = 360.0 * i / CIRCLE_VERTICES
            plat, plon = destination_point(lat, lon, bearing, PLATFORM_BUFFER_KM)
            ring.append([_round(plon), _round(plat)])
        ring.append(ring[0])
        row = entry["row"]
        zone_id = f"moe_platform_500m_{row:03d}_{_slug(entry['name'])}"
        name = f"Offshore designated area (500 m) - {entry['name']} [Table A row {row}]"
        features.append(_feature(
            zone_id, name, "restricted", PLATFORM_AUTHORITY, PLATFORM_SOURCE_URL,
            False, ring, PLATFORM_APPLIES_TO))
    return features


def malvan_feature() -> dict:
    """Existing approximate Malvan box (kept unchanged until an official boundary arrives)."""
    src = _load_json(SOURCES_DIR / "mh_malvan_marine_sanctuary_approx.json")
    return src["zone"]


def build() -> dict:
    """Deterministic FeatureCollection: Malvan, 3 Goa areas, platform circles."""
    features = [malvan_feature(), *goa_features(), *platform_features()]
    return {"type": "FeatureCollection", "features": features}


def render(doc: dict) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if zones.geojson differs from the sources (do not write)")
    args = parser.parse_args(argv)
    doc = build()
    text = render(doc)
    n_goa = len(goa_features())
    n_platform = len(platform_features())
    n_total = len(doc["features"])
    if n_total != 1 + n_goa + n_platform:
        print("ERROR: unexpected zone count", file=sys.stderr)
        return 1
    if args.check:
        current = ZONES_FILE.read_text(encoding="utf-8") if ZONES_FILE.exists() else ""
        if current != text:
            print(f"FAIL: {ZONES_FILE.relative_to(ROOT)} is out of date; "
                  f"run python scripts/build_zones.py", file=sys.stderr)
            return 1
        print(f"OK: {ZONES_FILE.relative_to(ROOT)} matches sources "
              f"({n_total} zones: 1 Malvan + {n_goa} Goa + {n_platform} platform 500 m)")
        return 0
    ZONES_FILE.write_text(text, encoding="utf-8")
    print(f"WROTE: {ZONES_FILE.relative_to(ROOT)} "
          f"({n_total} zones: 1 Malvan + {n_goa} Goa + {n_platform} platform 500 m)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
