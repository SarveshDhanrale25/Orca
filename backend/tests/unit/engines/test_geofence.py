import json
from datetime import date

import pytest

import app.tools as tools
from app.config import settings
from app.engines.geofence_engine import load_zones, season_active
from conftest import WHEN, contract_errors

SQUARE = lambda lo, la, w, h: {"type": "Polygon", "coordinates": [[[lo, la], [lo + w, la], [lo + w, la + h],   # noqa: E731
                                                                   [lo, la + h], [lo, la]]]}


def _zones():
    f = lambda g, **p: {"type": "Feature", "geometry": g, "properties": p}                                   # noqa: E731
    return {"type": "FeatureCollection", "features": [
        f(SQUARE(72.0, 18.0, 0.5, 0.5), zone_id="z_always", name="Always zone", zone_type="restricted",
          authority="Test authority", source_url="https://example.org/a"),
        f(SQUARE(73.0, 16.0, 0.5, 0.5), zone_id="z_season", name="Monsoon ban", zone_type="other_official",
          authority="Test authority", season={"start": "06-01", "end": "07-31"}, applies_to="mechanised vessels"),
        f(SQUARE(71.0, 15.0, 0.5, 0.5), zone_id="z_approx", name="Approx sanctuary", zone_type="protected_area",
          authority="Test authority", verified=False)]}


@pytest.fixture
def zones_dir(tmp_path, monkeypatch):
    d = tmp_path / "geofences"
    d.mkdir()
    (d / "zones.geojson").write_text(json.dumps(_zones()), encoding="utf-8")
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path


def test_season_logic_including_year_wrap():
    assert season_active(((6, 1), (7, 31)), date(2026, 6, 1)) and season_active(((6, 1), (7, 31)), date(2026, 7, 31))
    assert not season_active(((6, 1), (7, 31)), date(2026, 8, 1))
    assert season_active(((11, 15), (2, 15)), date(2027, 1, 10)) and not season_active(((11, 15), (2, 15)), date(2026, 6, 1))


def test_point_inside_outside_and_edge(zones_dir):
    assert tools.check_geofence(lat=18.25, lon=72.25, time=WHEN)["inside_restricted"] is True
    assert tools.check_geofence(lat=17.0, lon=72.25, time=WHEN)["inside_restricted"] is False
    assert tools.check_geofence(lat=18.0, lon=72.0, time=WHEN)["inside_restricted"] is True      # corner = inside


def test_output_matches_contract_and_names_the_zone(zones_dir):
    out = tools.check_geofence(lat=18.25, lon=72.25, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == [] and out["status"] == "ok"
    assert out["zones"] == [{"zone_id": "z_always", "name": "Always zone", "zone_type": "restricted",
                             "authority": "Test authority", "source_url": "https://example.org/a"}]
    ev = out["evidence"][0]
    assert ev["source"]["source_id"] == "geofence_registry" and ev["freshness"]["status"] == "unknown"


def test_seasonal_zone_only_counts_in_season(zones_dir):
    summer = "2026-06-15T10:00:00+05:30"
    assert tools.check_geofence(lat=16.25, lon=73.25, time=summer)["inside_restricted"] is True
    assert tools.check_geofence(lat=16.25, lon=73.25, time=WHEN)["inside_restricted"] is False       # December


def test_no_time_means_seasonal_rules_are_flagged_not_guessed(zones_dir):
    out = tools.check_geofence(lat=16.25, lon=73.25)
    assert out["status"] == "partial" and out["inside_restricted"] is False
    assert any("not checked because no time was given" in x for x in out["limitations"])
    assert contract_errors("GeofenceOutput", out) == []


def test_unverified_boundary_is_disclosed(zones_dir):
    out = tools.check_geofence(lat=15.25, lon=71.25, time=WHEN)
    assert out["inside_restricted"] is True and any("unverified" in x for x in out["limitations"])


def test_route_crossing_reports_segments(zones_dir):
    path = [{"lat": 17.0, "lon": 71.0}, {"lat": 18.25, "lon": 72.25}, {"lat": 19.0, "lon": 73.5}]
    out = tools.check_route_geofence(path=path, time=WHEN)
    assert contract_errors("GeofenceOutput", out) == [] and out["inside_restricted"] is True
    assert {(s["from_index"], s["to_index"]) for s in out["violating_segments"]} == {(0, 1), (1, 2)}
    clear = tools.check_route_geofence(path=[{"lat": 17.0, "lon": 74.0}, {"lat": 17.5, "lon": 74.5}], time=WHEN)
    assert clear["inside_restricted"] is False and clear["violating_segments"] == []


def test_route_can_cross_a_zone_without_any_point_inside_it(zones_dir):
    path = [{"lat": 18.25, "lon": 71.5}, {"lat": 18.25, "lon": 73.0}]          # both ends outside, line passes through
    assert tools.check_route_geofence(path=path, time=WHEN)["inside_restricted"] is True


def test_no_zone_file_is_insufficient_data_not_all_clear(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    out = tools.check_geofence(lat=18.25, lon=72.25, time=WHEN)
    assert out["status"] == "insufficient_data" and out["inside_restricted"] is None
    assert contract_errors("GeofenceOutput", out) == [] and any("does NOT mean" in x for x in out["limitations"])


@pytest.mark.parametrize("call", [
    lambda: tools.check_geofence(lat=95, lon=72.0, time=WHEN), lambda: tools.check_geofence(lat="x", lon=1),
    lambda: tools.check_geofence(lat=18, lon=72, time="2026-12-06T06:00:00Z"),
    lambda: tools.check_route_geofence(path=[{"lat": 18, "lon": 72}], time=WHEN),
    lambda: tools.check_route_geofence(path="nope")])
def test_bad_input_is_an_error_envelope(zones_dir, call):
    out = call()
    assert out["status"] == "error" and contract_errors("GeofenceOutput", out) == []


def test_repo_zone_file_is_valid_geojson():
    from pathlib import Path
    f = Path(__file__).resolve().parents[4] / "data" / "geofences" / "zones.geojson"
    if f.exists():
        zs = load_zones(f)
        assert all(z.zone_id and z.authority and z.geometry.is_valid for z in zs)


def test_repo_zone_file_flags_the_approximate_sanctuary():
    from pathlib import Path
    f = Path(__file__).resolve().parents[4] / "data" / "geofences" / "zones.geojson"
    zs = {z.zone_id: z for z in load_zones(f)}
    m = zs["mh_malvan_marine_sanctuary_approx"]
    assert m.verified is False and m.geometry.is_valid and m.geometry.contains(__import__("shapely.geometry").geometry.Point(73.466, 16.04))
