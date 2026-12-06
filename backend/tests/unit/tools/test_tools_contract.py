import json

import pytest

import app.tools as tools
from conftest import WHEN, contract_errors, make_copernicus


def test_ocean_ok_matches_contract_and_values(data_dir):
    out = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("OceanConditionsOutput", out) == []
    c = out["conditions"]
    assert out["status"] == "ok" and c["wave_height_m"]["value"] == 1.2
    assert c["current_speed_ms"]["value"] == 0.5 and c["chlorophyll_mg_m3"]["value"] == 0.8
    assert len(out["evidence"]) == 3 and {e["is_fixture"] for e in out["evidence"]} == {True}
    json.dumps(out)                                              # must be JSON-serialisable


def test_every_number_points_at_real_evidence(data_dir):
    out = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    ids = {e["evidence_id"] for e in out["evidence"]}
    for m in out["conditions"].values():
        assert m["value"] is None or set(m["evidence_ids"]) <= ids and m["evidence_ids"]


def test_missing_chlorophyll_gives_partial_not_a_guess(data_dir):
    (data_dir / "fixtures" / "copernicus" / "chl_mumbai_goa.nc").unlink()
    out = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("OceanConditionsOutput", out) == []
    assert out["status"] == "partial" and out["conditions"]["chlorophyll_mg_m3"]["value"] is None
    assert any("chlorophyll" in x.lower() for x in out["limitations"])


def test_land_point_is_snapped_and_explained(data_dir):
    out = tools.get_ocean_conditions(lat=18.5, lon=72.95, time=WHEN)
    assert out["status"] in ("ok", "partial") and any("nearest ocean cell" in x for x in out["limitations"])


def test_inland_point_is_insufficient_data(data_dir):
    out = tools.get_ocean_conditions(lat=18.5, lon=74.0, time=WHEN)
    assert contract_errors("OceanConditionsOutput", out) == []
    assert out["status"] == "insufficient_data" and all(m["value"] is None for m in out["conditions"].values())


@pytest.mark.parametrize("kw", [
    dict(lat=18.5, lon=72.0, time="2026-12-06T06:00:00Z"),        # UTC not accepted
    dict(lat=18.5, lon=72.0, time="tomorrow"),
    dict(lat=95, lon=72.0, time=WHEN),
    dict(lat="abc", lon=72.0, time=WHEN)])
def test_bad_input_returns_error_envelope(data_dir, kw):
    out = tools.get_ocean_conditions(**kw)
    assert out["status"] == "error" and contract_errors("OceanConditionsOutput", out) == []


def test_no_data_files_at_all_is_honest(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    out = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    assert out["status"] == "insufficient_data" and contract_errors("OceanConditionsOutput", out) == []


def test_weather_is_partial_until_warnings_are_checked(data_dir):
    out = tools.get_weather_hazards(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("WeatherHazardsOutput", out) == []
    assert out["status"] == "partial" and out["active_warnings"] == []
    assert out["hazards"]["visibility_km"]["value"] == 9.38 and out["hazards"]["wind_speed_ms"]["value"] == 5.0
    assert any("do not" in x or "does not" in x for x in out["limitations"])


def test_weather_outside_area_is_insufficient(data_dir):
    out = tools.get_weather_hazards(lat=10.0, lon=72.0, time=WHEN)
    assert out["status"] == "insufficient_data" and contract_errors("WeatherHazardsOutput", out) == []


@pytest.mark.parametrize("name,def_name,kw", [
    ("compute_risk", "RiskOutput", dict(lat=18.5, lon=72.0, time=WHEN)),
    ("compute_pfz", "PFZOutput", dict(bbox=[70.5, 14.5, 74.5, 19.5], time=WHEN)),
    ("check_geofence", "GeofenceOutput", dict(lat=18.5, lon=72.0)),
    ("check_route_geofence", "GeofenceOutput", dict(path=[{"lat": 18.5, "lon": 72.0}, {"lat": 15.5, "lon": 73.5}])),
    ("compute_route", "RouteOutput", dict(start={"lat": 18.9, "lon": 72.8}, end={"lat": 15.5, "lon": 73.8}, time=WHEN)),
    ("run_quality_gate", "QualityGateOutput", dict(evidence_list=[]))])
def test_stubs_are_valid_and_say_not_implemented(name, def_name, kw):
    out = getattr(tools, name)(**kw)
    assert contract_errors(def_name, out) == [] and out["status"] == "error" and out["function"] == name


def test_all_names_b_registers_exist():
    for n in ("get_ocean_conditions", "get_weather_hazards", "compute_risk", "compute_pfz", "check_geofence",
              "compute_route", "run_quality_gate"):
        assert callable(getattr(tools, n))
