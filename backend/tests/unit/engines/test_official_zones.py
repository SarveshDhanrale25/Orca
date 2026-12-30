"""W1 Gate D zone tests: official Goa polygons + derived platform 500 m circles.

Checks inside/outside/edge behaviour, route crossings, the build/verify scripts
and that the committed file matches the official source coordinates.
"""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))

import build_zones                                            # noqa: E402
import verify_zones                                           # noqa: E402
from app.tools import check_geofence, check_route_geofence    # noqa: E402
from conftest import WHEN, contract_errors                    # noqa: E402

ZONES_PATH = ROOT / "data" / "geofences" / "zones.geojson"


def _doc() -> dict:
    return json.loads(ZONES_PATH.read_text(encoding="utf-8"))


def _feature(doc: dict, zone_id: str) -> dict:
    return next(f for f in doc["features"] if f["properties"]["zone_id"] == zone_id)


# ---------------- script-built data ----------------

def test_committed_zones_match_sources_and_verify_script_passes():
    assert build_zones.main(["--check"]) == 0
    assert verify_zones.verify_file() == []
    doc = _doc()
    assert len(doc["features"]) == 128
    kinds = {}
    for f in doc["features"]:
        p = f["properties"]
        kind = ("goa" if p["zone_id"].startswith("ga_no_fishing_")
                else "platform" if p["zone_id"].startswith("moe_platform_500m_")
                else "malvan")
        kinds[kind] = kinds.get(kind, 0) + 1
        assert p["verified"] is (kind == "goa")
    assert kinds == {"malvan": 1, "goa": 3, "platform": 124}


def test_build_output_is_deterministic_and_matches_committed_file():
    first = build_zones.render(build_zones.build())
    second = build_zones.render(build_zones.build())
    assert first == second
    assert first == ZONES_PATH.read_text(encoding="utf-8")


def test_official_sources_record_datum_and_official_urls():
    goa = json.loads((ROOT / "data/geofences/sources/ga_no_fishing_2022.json").read_text(encoding="utf-8"))
    table = json.loads((ROOT / "data/geofences/sources/so2565e_2025_table_a.json").read_text(encoding="utf-8"))
    assert "DF/ENF/FSHNG-ZNE-NOTI/2022" in goa["order_ref"]
    assert "datum" in goa["datum_note"].lower()
    assert table["datum"] == "WGS-84 (Table A in S.O. 2565(E))"
    assert table["legal_distance_m"] == 500
    assert len(table["entries"]) == 172
    assert sum(1 for e in table["entries"] if e["in_region"]) == 124
    assert all(e["in_region"] is False for e in table["entries"] if e["row"] in (1, 170, 172))


# ---------------- Goa official polygons: inside / outside / edge ----------------

@pytest.mark.parametrize("zone_id,lat,lon", [
    ("ga_no_fishing_area_a_2022", 15.37, 73.8033333),
    ("ga_no_fishing_area_b_2022", 15.3533333, 73.8116667),
    ("ga_no_fishing_area_c_2022", 15.3066667, 73.695),
])
def test_goa_area_centres_are_inside_verified_restricted_zones(zone_id, lat, lon):
    out = check_geofence(lat=lat, lon=lon, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == []
    assert out["status"] == "ok" and out["inside_restricted"] is True
    hit = next(z for z in out["zones"] if z["zone_id"] == zone_id)
    assert hit["zone_type"] == "restricted" and hit["authority"] == "Government of Goa, Department of Fisheries"
    assert "No-fishing-Zone-dated-15-12-2022.pdf" in hit["source_url"]
    assert not any("unverified" in x for x in out["limitations"])     # verified zone
    assert any("all fishing vessels" in x for x in out["limitations"])


def test_goa_order_has_no_season_so_no_time_still_checks_it():
    out = check_geofence(lat=15.37, lon=73.8033333)
    assert out["status"] == "ok" and out["inside_restricted"] is True
    assert any(z["zone_id"] == "ga_no_fishing_area_a_2022" for z in out["zones"])
    assert not any("not checked because no time" in x for x in out["limitations"])


def test_point_just_outside_goa_area_a_is_not_inside():
    # ~200 m west/south of area A (order coordinates 15°22.05'-22.35'N, 73°48.05'-48.35'E)
    out = check_geofence(lat=15.366, lon=73.800, time=WHEN)
    assert out["inside_restricted"] is False and out["zones"] == []


def test_goa_area_boundary_vertex_and_edge_count_as_inside():
    doc = _doc()
    ring = _feature(doc, "ga_no_fishing_area_a_2022")["geometry"]["coordinates"][0]
    corner = ring[0]                               # official vertex a (south-west corner)
    mid_edge = [(ring[0][0] + ring[1][0]) / 2.0, (ring[0][1] + ring[1][1]) / 2.0]  # mid of west edge
    for lon, lat in (corner, mid_edge):
        out = check_geofence(lat=lat, lon=lon, time=WHEN)
        assert out["inside_restricted"] is True
        assert any(z["zone_id"] == "ga_no_fishing_area_a_2022" for z in out["zones"])


def test_goa_area_route_crossing_with_both_endpoints_outside():
    path = [{"lat": 15.37, "lon": 73.795}, {"lat": 15.37, "lon": 73.81}]
    assert check_geofence(lat=15.37, lon=73.795, time=WHEN)["inside_restricted"] is False
    assert check_geofence(lat=15.37, lon=73.81, time=WHEN)["inside_restricted"] is False
    out = check_route_geofence(path=path, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == []
    assert out["inside_restricted"] is True
    hits = {(s["from_index"], s["to_index"], s["zone_id"]) for s in out["violating_segments"]}
    assert (0, 1, "ga_no_fishing_area_a_2022") in hits


# ---------------- Derived platform 500 m circles ----------------

def test_platform_circle_center_inside_and_discloses_derived_limits():
    out = check_geofence(lat=18.655277777777776, lon=70.98138888888889, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == []
    assert out["inside_restricted"] is True
    assert any(z["zone_id"] == "moe_platform_500m_086_d1" for z in out["zones"])
    joined = " ".join(out["limitations"])
    assert "approximate, unverified boundary" in joined
    assert "para 3 exceptions apply" in joined
    assert "list may be incomplete" in joined
    assert "derived 500 m" in joined


def test_platform_circle_outside_point_one_km_north_is_clear():
    # Table A row 86 (D1) is at 18.65528 N, 70.98139 E; ~1 km north is outside
    # all 500 m circles.
    out = check_geofence(lat=18.664278, lon=70.981389, time=WHEN)
    assert out["inside_restricted"] is False and out["zones"] == []


def test_platform_circle_edge_vertex_counts_as_inside_and_is_500m_from_source():
    doc = _doc()
    ring = _feature(doc, "moe_platform_500m_086_d1")["geometry"]["coordinates"][0]
    lon, lat = ring[0]
    assert abs(verify_zones.great_circle_km(18.655277777777776, 70.98138888888889, lat, lon) - 0.5) < 0.002
    out = check_geofence(lat=lat, lon=lon, time=WHEN)
    assert out["inside_restricted"] is True
    assert any(z["zone_id"] == "moe_platform_500m_086_d1" for z in out["zones"])


def test_platform_circle_route_crossing_and_clear_route():
    crossing = [{"lat": 18.655278, "lon": 70.976}, {"lat": 18.655278, "lon": 70.991}]
    out = check_route_geofence(path=crossing, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == []
    assert out["inside_restricted"] is True
    assert any(s["zone_id"] == "moe_platform_500m_086_d1" for s in out["violating_segments"])

    clear = check_route_geofence(path=[{"lat": 17.0, "lon": 73.0}, {"lat": 17.1, "lon": 73.1}], time=WHEN)
    assert clear["inside_restricted"] is False and clear["violating_segments"] == []


# ---------------- verify_zones failures (missing / bad input) ----------------

def _mut_missing_prop(d):
    _feature(d, "ga_no_fishing_area_a_2022")["properties"].pop("source_url")


def _mut_bad_type(d):
    _feature(d, "ga_no_fishing_area_a_2022")["properties"]["zone_type"] = "banana"


def _mut_unclosed(d):
    _feature(d, "ga_no_fishing_area_a_2022")["geometry"]["coordinates"][0][-1] = [73.8, 15.3]


def _mut_bowtie(d):
    _feature(d, "ga_no_fishing_area_a_2022")["geometry"] = {
        "type": "Polygon",
        "coordinates": [[[73.8008333, 15.3675], [73.8058333, 15.3725],
                         [73.8008333, 15.3725], [73.8058333, 15.3675],
                         [73.8008333, 15.3675]]],
    }


def _mut_malvan_verified(d):
    _feature(d, "mh_malvan_marine_sanctuary_approx")["properties"]["verified"] = True


def _mut_goa_unverified(d):
    _feature(d, "ga_no_fishing_area_a_2022")["properties"]["verified"] = False


def _mut_outside_bbox(d):
    _feature(d, "mh_malvan_marine_sanctuary_approx")["geometry"]["coordinates"][0][0] = [80.0, 16.01]


def _mut_wrong_radius(d):
    _feature(d, "moe_platform_500m_086_d1")["geometry"]["coordinates"][0][0] = [70.99, 18.65]


def _mut_wrong_area(d):
    _feature(d, "ga_no_fishing_area_a_2022")["geometry"]["coordinates"][0][1] = [73.86, 15.3725]


def _mut_no_disclosure(d):
    _feature(d, "moe_platform_500m_086_d1")["properties"].pop("applies_to")


def _mut_missing_zone(d):
    d["features"].remove(_feature(d, "moe_platform_500m_086_d1"))


def _mut_unexpected_zone(d):
    extra = copy.deepcopy(_feature(d, "ga_no_fishing_area_a_2022"))
    extra["properties"]["zone_id"] = "ga_unexpected_extra"
    d["features"].append(extra)


@pytest.mark.parametrize("mutate,needle", [
    (_mut_missing_prop, "missing required property"),
    (_mut_bad_type, "invalid zone_type"),
    (_mut_unclosed, "not closed"),
    (_mut_bowtie, "invalid"),
    (_mut_malvan_verified, "must remain verified:false"),
    (_mut_goa_unverified, "verified:false is not approved"),
    (_mut_outside_bbox, "outside REGION_BBOX"),
    (_mut_wrong_radius, "Table A point"),
    (_mut_wrong_area, "area"),
    (_mut_no_disclosure, "disclose"),
    (_mut_missing_zone, "MISSING zone"),
    (_mut_unexpected_zone, "UNEXPECTED zone"),
])
def test_verify_zones_rejects_corrupted_or_unapproved_zones(mutate, needle):
    doc = _doc()
    mutate(doc)
    errors = verify_zones.verify_zones(doc)
    assert errors and any(needle in e for e in errors)
    assert "OK" not in " ".join(errors)


def test_verify_zones_rejects_bad_shapes_and_missing_files(tmp_path):
    assert verify_zones.verify_zones({"type": "FeatureCollection", "features": "nope"}) == [
        "zones file is not a GeoJSON FeatureCollection with a features list"]
    assert verify_zones.verify_file(tmp_path / "missing.geojson")[0].startswith("zone file not found")
    bad = tmp_path / "bad.geojson"
    bad.write_text("{not json", encoding="utf-8")
    assert verify_zones.verify_file(bad)[0].startswith("zone file is not valid JSON")
    doc = _doc()
    doc["features"][0]["geometry"] = {"type": "Point", "coordinates": [73.45, 16.04]}
    errors = verify_zones.verify_zones(doc)
    assert any("geometry must be Polygon" in e for e in errors)
