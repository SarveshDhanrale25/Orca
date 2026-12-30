"""Tests for the public `compute_route` tool (W2, Gate F route policy).

Why these matter: B calls compute_route(start, end, time) for every route
question. These tests prove:
- the real tool returns a contract-valid RouteOutput for every status,
- land where GEBCO elevation >= 0 m and active zones are blocked,
- the PROPOSED cost formula uses only approved risk YAML points,
- missing wave/wind/warning data is disclosed and never penalised or hidden,
- severe path cells and active official warnings are stated FIRST in reason
  and limitations (a low cost never makes a dangerous route look safe),
- seasonal zones are judged at the requested IST date,
- real GEBCO/fixture routes (Mumbai-Ratnagiri-Goa offshore points) cross zero
  land cells and zero active zones and finish well inside the 8 s tool timeout,
- C1: land route endpoints snap to the nearest GEBCO sea cell outside every
  zone within 15 km, disclose original/moved/distance and the "not an official
  harbour or departure point" label in reason+limitations, inland points with
  no sea cell within 15 km still fail, and real Mumbai->Goa / Mumbai->Ratnagiri
  chat routes return zero land/zone-crossing paths deterministically under 3 s,
- the route reaches B's chat answer/map layer intact.
"""
from __future__ import annotations

import asyncio
import copy
import json
import shutil
import time
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

import app.tools as tools
from app.config import settings
from app.connectors.gebco_connector import GebcoConnector
from app.engines.distance_engine import km_to_nm
from app.engines.geofence_engine import load_zones, split_by_time, violating_segments
from app.engines.route_astar import _edges, _point_cell, _segment_hits_land
from app.fixture_clock import fixture_iso, integration_demo_now_ist
from app.processing.normaliser import parse_ist
from app.processing.point_extractor import haversine_km
from app.schemas import QueryRequest
from app.supervisor.orchestrator import handle_query
from conftest import WHEN, alert, contract_errors, make_warnings
from route_helpers import full_route_dataset, zone_feature

DISCLAIMER = "Computed route is not a guaranteed safe route."
DRAFT_NOTE = "Not checked against vessel draft, reefs or official nautical charts."
ROOT = Path(__file__).resolve().parents[4]
REAL_DATA = ROOT / "data"

START = {"lat": 18.0, "lon": 72.0}
END = {"lat": 16.5, "lon": 73.5}

# Offshore sea points verified against the real GEBCO_2026 fixture (negative elevation).
# The gazetteer city points are on land and are covered by a separate test below.
REAL_ROUTES = [
    ("Mumbai-Ratnagiri", {"lat": 18.93, "lon": 72.78}, {"lat": 16.98, "lon": 73.25}),
    ("Ratnagiri-Goa", {"lat": 16.98, "lon": 73.25}, {"lat": 15.30, "lon": 73.80}),
    ("Mumbai-Goa", {"lat": 18.93, "lon": 72.78}, {"lat": 15.30, "lon": 73.80}),
]


def _activate(path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", path)
    monkeypatch.setattr(settings, "data_mode", "fixtures")
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "groq_api_key", "")


def _warnings_empty_but_alive(path: Path) -> None:
    make_warnings(path / "fixtures" / "warnings", [], newest=fixture_iso(0, 9))


@pytest.fixture
def route_data(tmp_path, monkeypatch):
    full_route_dataset(tmp_path)
    _warnings_empty_but_alive(tmp_path)
    _activate(tmp_path, monkeypatch)
    return tmp_path


def _custom_data(tmp_path, monkeypatch, **kwargs) -> Path:
    full_route_dataset(tmp_path, **kwargs)
    _warnings_empty_but_alive(tmp_path)
    _activate(tmp_path, monkeypatch)
    return tmp_path


# ---------- happy path, contract and policy sentences ----------

def test_happy_path_is_contract_valid_and_states_policy(route_data):
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["function"] == "compute_route" and out["status"] == "ok"
    assert out["inputs_used"] == {"start": START, "end": END, "time": WHEN}
    path = out["path"]
    assert path["type"] == "LineString" and len(path["coordinates"]) >= 2
    assert path["coordinates"][0] == pytest.approx([START["lon"], START["lat"]])
    assert path["coordinates"][-1] == pytest.approx([END["lon"], END["lat"]])
    assert all(len(c) == 2 for c in path["coordinates"])
    assert out["distance_km"] > 0
    assert out["distance_nm"] == pytest.approx(km_to_nm(out["distance_km"]))
    cost = out["cost_breakdown"]
    assert cost["distance"] == pytest.approx(out["distance_km"])
    assert cost["current_penalty"] == 0.0
    assert cost["wave_penalty"] == 0.0 and cost["hazard_penalty"] == 0.0
    assert cost["total"] == pytest.approx(out["distance_km"])
    assert out["disclaimer"] == DISCLAIMER
    assert DRAFT_NOTE in out["limitations"]
    assert DRAFT_NOTE in out["reason"]
    assert "PROPOSED" in out["reason"]
    assert any("not a safety guarantee" in x for x in out["limitations"])
    assert "current_penalty is 0" in " ".join(out["limitations"])
    # Normal (calm) route: the draft/depth caveat is the first limitation.
    assert out["limitations"][0] == DRAFT_NOTE
    types = {h["type"] for h in out["hazards_avoided"]}
    assert {"land", "geofence", "high_waves", "strong_wind", "official_warning_area"} <= types
    # Evidence carries the official sources used, all contract-valid.
    sources = {e["source"]["source_id"] for e in out["evidence"]}
    assert {"gebco", "geofence_registry", "copernicus_marine", "open_meteo", "sachet_ndma"} <= sources
    assert any(e["data_kind"] == "static" and e["source"]["source_id"] == "gebco"
               for e in out["evidence"])
    json.dumps(out)


def test_wave_and_wind_penalties_use_approved_yaml_points(tmp_path, monkeypatch):
    _custom_data(tmp_path, monkeypatch, wave_m=1.3, wind_ms=10.0)
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok"
    d = out["distance_km"]
    cost = out["cost_breakdown"]
    # wave 1.3 m = moderate = 25 points; wind 10 m/s = 19.44 kt = moderate = 25 points.
    assert cost["wave_penalty"] == pytest.approx(d * 25 / 100.0)
    assert cost["hazard_penalty"] == pytest.approx(d * 25 / 100.0)
    assert cost["current_penalty"] == 0.0
    assert cost["total"] == pytest.approx(d * 1.5)
    assert "WARNING:" not in out["reason"]
    assert "not a safety guarantee" in " ".join(out["limitations"])


# ---------- zones: blocked, detour, seasonal ----------

def test_route_detours_around_active_zone_with_zero_crossings(tmp_path, monkeypatch):
    zone = zone_feature("test_barrier", "Test barrier", 72.6, 17.25, 72.9, 17.75, verified=False)
    full_route_dataset(tmp_path, zone_features=[zone])
    _warnings_empty_but_alive(tmp_path)
    _activate(tmp_path, monkeypatch)
    start, end = {"lat": 17.5, "lon": 72.0}, {"lat": 17.5, "lon": 73.0}
    out = tools.compute_route(start=start, end=end, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok"
    coords = out["path"]["coordinates"]
    pts = [(c[1], c[0]) for c in coords]
    zones = load_zones(tmp_path / "geofences" / "zones.geojson")
    active, _ = split_by_time(zones, parse_ist(WHEN))
    assert len(active) == 1
    assert violating_segments(active, pts) == []
    from app.engines.distance_engine import great_circle_km
    assert out["distance_km"] > great_circle_km(17.5, 72.0, 17.5, 73.0) * 1.05
    assert "1 active official zone(s)" in out["reason"]
    assert any("1 active zone(s) excluded" in x for x in out["limitations"])


def test_start_inside_active_zone_is_insufficient_data(tmp_path, monkeypatch):
    zone = zone_feature("test_start_zone", "Start closure", 71.9, 17.9, 72.1, 18.1, verified=False)
    _custom_data(tmp_path, monkeypatch, zone_features=[zone])
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "insufficient_data" and out["path"] is None
    assert "Start closure" in out["reason"] and "zone" in out["reason"].lower()
    assert DRAFT_NOTE in out["limitations"]
    assert out["disclaimer"] == DISCLAIMER


def test_seasonal_zone_is_judged_at_requested_ist_date(tmp_path, monkeypatch):
    zone = zone_feature("test_seasonal", "Monsoon closure", 71.9, 17.9, 72.1, 18.1,
                        season={"start": "06-01", "end": "07-31"})
    _custom_data(tmp_path, monkeypatch, zone_features=[zone])
    # December: monsoon zone inactive -> route succeeds and does not exclude it.
    dec = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", dec) == []
    assert dec["status"] == "ok" and dec["path"] is not None
    assert "0 active official zone(s)" in dec["reason"]
    # July: same zone active -> start is blocked by the official seasonal zone.
    jul = tools.compute_route(start=START, end=END, time="2026-07-06T11:30:00+05:30")
    assert contract_errors("RouteOutput", jul) == []
    assert jul["status"] == "insufficient_data" and jul["path"] is None
    assert "Monsoon closure" in jul["reason"]


# ---------- land endpoint snapping (C1), land/start/end/unreachable/outside grid ----------

def test_land_endpoint_within_15km_is_moved_and_disclosed(tmp_path, monkeypatch):
    """C1: a coastal land endpoint moves to the nearest sea cell and says so."""
    dataset = full_route_dataset(tmp_path, land_box=(71.9, 17.9, 72.1, 18.1))
    _warnings_empty_but_alive(tmp_path)
    _activate(tmp_path, monkeypatch)
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok" and out["path"] is not None
    assert out["inputs_used"] == {"start": START, "end": END, "time": WHEN}
    coords = out["path"]["coordinates"]
    moved = (coords[0][1], coords[0][0])
    original = (START["lat"], START["lon"])
    assert moved != original
    assert coords[-1] == pytest.approx([END["lon"], END["lat"]])
    dist = float(haversine_km(original[0], original[1], moved[0], moved[1]))
    assert 0.0 < dist <= 15.0
    assert out["distance_km"] > 0.0
    # Synthetic grid check: moved point is a sea cell outside every zone.
    lats_syn = np.round(np.linspace(14.5, 19.5, 41), 4)
    lons_syn = np.round(np.linspace(70.5, 74.5, 41), 4)
    lat_edges, lon_edges = _edges(lats_syn), _edges(lons_syn)
    elev = dataset["elevation"].astype("float64")
    moved_cell = _point_cell(moved[0], moved[1], lat_edges, lon_edges)
    assert moved_cell is not None and elev[moved_cell] < 0.0
    zones = load_zones(tmp_path / "geofences" / "zones.geojson")
    assert not any(z.geometry.intersects(Point(moved[1], moved[0])) for z in zones)
    sentence_bits = (
        "was on land at (18.0000, 72.0000)",
        f"({moved[0]:.4f}, {moved[1]:.4f})",
        f"{dist:.2f} km away",
        "not an official harbour or departure point",
    )
    for bit in sentence_bits:
        assert bit in out["reason"]
        assert any(bit in x for x in out["limitations"])
    assert DRAFT_NOTE in out["reason"] and DRAFT_NOTE in out["limitations"]
    assert out["disclaimer"] == DISCLAIMER
    # The final path itself still has zero land/zone crossings.
    pts = [(c[1], c[0]) for c in coords]
    for a, b in zip(pts[:-1], pts[1:]):
        assert not _segment_hits_land(a[0], a[1], b[0], b[1], lat_edges, lon_edges, elev)
    assert violating_segments(zones, pts) == []


def test_inland_point_with_no_sea_within_15km_is_insufficient_data(tmp_path, monkeypatch):
    """C1: no sea cell within 15 km means the endpoint is not moved and the route fails."""
    _custom_data(tmp_path, monkeypatch, land_box=(71.5, 17.5, 72.5, 18.5))
    start_land = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", start_land) == []
    assert start_land["status"] == "insufficient_data" and start_land["path"] is None
    assert start_land["distance_km"] is None and start_land["distance_nm"] is None
    assert start_land["cost_breakdown"] == {"distance": 0.0, "wave_penalty": 0.0,
                                            "current_penalty": 0.0, "hazard_penalty": 0.0,
                                            "total": 0.0}
    assert start_land["hazards_avoided"] == []
    assert "start point is on land" in start_land["reason"]
    assert "no GEBCO sea cell outside every zone was found within 15 km" in start_land["reason"]
    assert any("15 km" in x for x in start_land["limitations"])
    assert DRAFT_NOTE in start_land["limitations"]
    assert start_land["disclaimer"] == DISCLAIMER
    # Same land guard applies to the destination.
    end_land = tools.compute_route(start={"lat": 14.75, "lon": 70.75}, end=START, time=WHEN)
    assert contract_errors("RouteOutput", end_land) == []
    assert end_land["status"] == "insufficient_data" and end_land["path"] is None
    assert "end point is on land" in end_land["reason"]
    assert "no GEBCO sea cell outside every zone was found within 15 km" in end_land["reason"]
    assert DRAFT_NOTE in end_land["limitations"]


def test_unreachable_and_outside_grid_are_insufficient_data(tmp_path, monkeypatch):
    # A full-width land wall separates north and south.
    _custom_data(tmp_path, monkeypatch, land_box=(70.4, 16.95, 74.6, 17.05))
    unreachable = tools.compute_route(start=START, end={"lat": 16.0, "lon": 73.0}, time=WHEN)
    assert contract_errors("RouteOutput", unreachable) == []
    assert unreachable["status"] == "insufficient_data" and unreachable["path"] is None
    assert "No continuous water route" in unreachable["reason"]
    assert "No continuous water path" in " ".join(unreachable["limitations"])
    # Endpoint outside the GEBCO coverage.
    outside = tools.compute_route(start=START, end={"lat": 20.5, "lon": 72.0}, time=WHEN)
    assert contract_errors("RouteOutput", outside) == []
    assert outside["status"] == "insufficient_data" and outside["path"] is None
    assert "outside the GEBCO grid coverage" in outside["reason"]


# ---------- missing data: honest partial, no invented penalty ----------

def test_missing_waves_is_partial_without_wave_penalty(tmp_path, monkeypatch):
    data = _custom_data(tmp_path, monkeypatch, wind_ms=10.0)
    (data / "fixtures" / "copernicus" / "waves_mumbai_goa.nc").unlink()
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "partial"
    assert out["cost_breakdown"]["wave_penalty"] == 0.0
    # Wind still applies: 10 m/s = moderate = 25 points.
    assert out["cost_breakdown"]["hazard_penalty"] == pytest.approx(out["distance_km"] * 0.25)
    limits = " ".join(out["limitations"])
    assert "Wave height unavailable" in limits and "No wave penalty was applied" in limits
    assert "Partial result" in out["reason"]
    assert "copernicus_marine" not in {e["source"]["source_id"] for e in out["evidence"]}


def test_missing_wind_is_partial_without_wind_penalty(tmp_path, monkeypatch):
    data = _custom_data(tmp_path, monkeypatch, wave_m=1.3)
    (data / "fixtures" / "open_meteo" / "grid.json").unlink()
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "partial"
    assert out["cost_breakdown"]["hazard_penalty"] == 0.0
    assert out["cost_breakdown"]["wave_penalty"] == pytest.approx(out["distance_km"] * 0.25)
    limits = " ".join(out["limitations"])
    assert "Wind speed unavailable" in limits and "No wind penalty was applied" in limits
    assert "open_meteo" not in {e["source"]["source_id"] for e in out["evidence"]}


def test_missing_warning_feed_is_partial_and_does_not_claim_no_warnings(route_data):
    shutil.rmtree(route_data / "fixtures" / "warnings")
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "partial"
    limits = " ".join(out["limitations"])
    assert "Official IMD/INCOIS warnings could not be confirmed" in limits
    assert "Official warnings have not been downloaded yet" in limits
    assert all(h["type"] != "official_warning_area" for h in out["hazards_avoided"])
    assert "sachet_ndma" not in {e["source"]["source_id"] for e in out["evidence"]}


# ---------- severe cells and active official warnings FIRST ----------

@pytest.mark.parametrize("wave_m,wind_ms,band,penalty_key", [
    (4.5, 5.0, "severe wave band", "wave_penalty"),
    (0.8, 35.0, "severe wind band", "hazard_penalty"),
])
def test_severe_path_cell_is_stated_first_and_penalty_does_not_claim_safety(
        tmp_path, monkeypatch, wave_m, wind_ms, band, penalty_key):
    _custom_data(tmp_path, monkeypatch, wave_m=wave_m, wind_ms=wind_ms)
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["reason"].startswith("WARNING: The computed path crosses")
    assert band in out["reason"]
    assert out["limitations"][0].startswith("WARNING: The computed path crosses")
    assert band in out["limitations"][0]
    assert "does not make this route safe" in out["limitations"][0]
    d = out["distance_km"]
    cost = out["cost_breakdown"]
    assert cost[penalty_key] == pytest.approx(d * 0.75)
    other = "hazard_penalty" if penalty_key == "wave_penalty" else "wave_penalty"
    assert cost[other] == pytest.approx(0.0)
    assert cost["total"] == pytest.approx(d * 1.75)
    types = {h["type"] for h in out["hazards_avoided"]}
    if penalty_key == "wave_penalty":
        assert "high_waves" not in types
    else:
        assert "strong_wind" not in types
    assert out["disclaimer"] == DISCLAIMER
    assert DRAFT_NOTE in out["limitations"]


def test_active_official_warning_is_stated_first(tmp_path, monkeypatch):
    full_route_dataset(tmp_path)
    make_warnings(tmp_path / "fixtures" / "warnings", [alert()])
    _activate(tmp_path, monkeypatch)
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok"
    assert out["reason"].startswith("WARNING: Official warning active for this area:")
    assert "High waves along the Konkan coast" in out["reason"]
    assert out["limitations"][0].startswith("WARNING: Official warning active for this area:")
    assert out["limitations"].index(DRAFT_NOTE) > 0
    assert all(h["type"] != "official_warning_area" for h in out["hazards_avoided"])
    assert any(e["source"]["source_id"] == "sachet_ndma"
               and e["data_kind"] == "official_warning" for e in out["evidence"])
    assert "not by a mapped warning polygon" in " ".join(out["limitations"])


def test_both_warning_and_severe_cell_are_both_first(tmp_path, monkeypatch):
    full_route_dataset(tmp_path, wave_m=4.5, wind_ms=5.0)
    make_warnings(tmp_path / "fixtures" / "warnings", [alert()])
    _activate(tmp_path, monkeypatch)
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["reason"].startswith("WARNING: Official warning active for this area:")
    assert "WARNING: The computed path crosses" in out["reason"]
    assert out["limitations"][0].startswith("WARNING: Official warning active for this area:")
    assert out["limitations"][1].startswith("WARNING: The computed path crosses")
    assert out["limitations"].index(DRAFT_NOTE) > 1


# ---------- bad input / missing or malformed core data ----------

ZERO_COST = {"distance": 0.0, "wave_penalty": 0.0, "current_penalty": 0.0,
             "hazard_penalty": 0.0, "total": 0.0}


@pytest.mark.parametrize("kw", [
    dict(end=END, time=WHEN),                                             # start missing
    dict(start=END, time=WHEN),                                           # end missing
    dict(start=[18.0, 72.0], end=END, time=WHEN),                         # not a Location object
    dict(start={"lat": 18.0}, end=END, time=WHEN),                        # lon missing
    dict(start={"lat": 18.0, "lon": 72.0, "name": "x"}, end=END, time=WHEN),
    dict(start={"lat": True, "lon": 72.0}, end=END, time=WHEN),           # bool is not a number
    dict(start={"lat": "18", "lon": 72.0}, end=END, time=WHEN),
    dict(start={"lat": float("nan"), "lon": 72.0}, end=END, time=WHEN),
    dict(start={"lat": float("inf"), "lon": 72.0}, end=END, time=WHEN),
    dict(start={"lat": 91.0, "lon": 72.0}, end=END, time=WHEN),
    dict(start={"lat": 18.0, "lon": 181.0}, end=END, time=WHEN),
    dict(start=START, end=["bad"], time=WHEN),
    dict(start=START, end=END),                                           # time missing
    dict(start=START, end=END, time="2026-12-06T06:00:00Z"),              # UTC not accepted
    dict(start=START, end=END, time="2026-12-06T11:30:00"),               # naive not accepted
    dict(start=START, end=END, time="tomorrow"),
])
def test_bad_input_returns_contract_valid_error(route_data, kw):
    out = tools.compute_route(**kw)
    assert contract_errors("RouteOutput", out) == []
    assert out["function"] == "compute_route" and out["status"] == "error"
    assert out["path"] is None and out["distance_km"] is None and out["distance_nm"] is None
    assert out["cost_breakdown"] == ZERO_COST
    assert out["hazards_avoided"] == [] and out["disclaimer"] == DISCLAIMER
    assert DRAFT_NOTE in out["limitations"]
    assert out["reason"]


def test_unknown_keyword_is_rejected_as_error(route_data):
    out = tools.compute_route(start=START, end=END, time=WHEN, foo="bar")
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "error" and "foo" in out["reason"]


def test_missing_gebco_is_insufficient_data_not_a_guess(route_data):
    for p in (route_data / "fixtures" / "gebco").iterdir():
        p.unlink()
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "insufficient_data" and out["path"] is None
    assert "no GEBCO elevation grid" in out["reason"]
    assert DRAFT_NOTE in out["limitations"]


def test_missing_zones_is_insufficient_data_not_unrestricted(route_data):
    (route_data / "geofences" / "zones.geojson").unlink()
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "insufficient_data" and out["path"] is None
    assert "no geofence zones" in out["reason"]
    assert "empty zone list does NOT mean" in " ".join(out["limitations"])


def test_malformed_core_files_are_error_contract_envelopes(route_data):
    (route_data / "fixtures" / "gebco" / "GEBCO_2026_n19.5_s14.5_w70.5_e74.5.nc").write_bytes(b"not netcdf")
    out = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "error" and "GEBCO" in out["reason"]
    # Restore a valid grid? Each test gets a fresh tmp copy; also test malformed zones separately.
    (route_data / "fixtures" / "gebco" / "GEBCO_2026_n19.5_s14.5_w70.5_e74.5.nc").unlink()
    from route_helpers import make_gebco
    import numpy as np
    lats = np.round(np.linspace(14.5, 19.5, 41), 4)
    lons = np.round(np.linspace(70.5, 74.5, 41), 4)
    make_gebco(route_data, lats, lons, np.full((41, 41), -20, dtype=np.int16))
    (route_data / "geofences" / "zones.geojson").write_text("{not json", encoding="utf-8")
    out2 = tools.compute_route(start=START, end=END, time=WHEN)
    assert contract_errors("RouteOutput", out2) == []
    assert out2["status"] == "error" and "Geofence" in out2["reason"]


# ---------- determinism ----------

def test_same_request_is_deterministic_apart_from_computed_at(route_data):
    first = tools.compute_route(start=START, end=END, time=WHEN)
    second = tools.compute_route(start=START, end=END, time=WHEN)
    a, b = copy.deepcopy(first), copy.deepcopy(second)
    assert a["status"] == "ok" and b["status"] == "ok"
    assert a["path"] == b["path"]
    assert a["cost_breakdown"] == b["cost_breakdown"]
    assert a["reason"] == b["reason"]
    a.pop("computed_at"), b.pop("computed_at")
    assert a == b


# ---------- chat end-to-end through B's handle_query ----------

def test_route_chat_answer_and_map_layer_end_to_end(tmp_path, monkeypatch):
    full_route_dataset(tmp_path)          # all-water synthetic grid covers Mumbai and Goa
    _warnings_empty_but_alive(tmp_path)
    _activate(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "demo_now_ist", fixture_iso(-1, 8))
    resp = asyncio.run(handle_query(QueryRequest(
        query="Route from Mumbai to Goa tomorrow 6 AM", language="en")))
    data = json.loads(resp.model_dump_json())
    route_layers = [layer for layer in data["map_layers"] if layer.get("type") == "route"]
    assert len(route_layers) == 1
    layer = route_layers[0]
    assert "not a guaranteed safe route" in layer["name"].lower()
    route = layer["data"]
    assert contract_errors("RouteOutput", route) == []
    assert route["function"] == "compute_route" and route["status"] == "ok"
    assert route["path"] is not None and len(route["path"]["coordinates"]) >= 2
    assert route["disclaimer"] == DISCLAIMER
    assert DRAFT_NOTE in " ".join(route["limitations"])
    assert any("not a guaranteed safe route" in c.lower() for c in data["caveats"])
    assert data["answer"]
    # Response still puts official warnings before map layers and serialises cleanly.
    keys = list(data.keys())
    assert keys.index("warnings") < keys.index("map_layers")


# ---------- real committed fixtures: Mumbai-Ratnagiri-Goa ----------

@pytest.fixture
def real_fixtures(monkeypatch):
    monkeypatch.setattr(settings, "data_dir", REAL_DATA)
    monkeypatch.setattr(settings, "data_mode", "fixtures")


@pytest.mark.parametrize("label,start,end", REAL_ROUTES, ids=[r[0] for r in REAL_ROUTES])
def test_real_fixture_routes_zero_land_and_zone_crossings(real_fixtures, label, start, end):
    t0 = time.perf_counter()
    out = tools.compute_route(start=start, end=end, time=WHEN)
    elapsed = time.perf_counter() - t0
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok", (label, out["reason"])
    assert out["path"] is not None
    coords = out["path"]["coordinates"]
    assert len(coords) >= 2
    assert coords[0] == pytest.approx([start["lon"], start["lat"]])
    assert coords[-1] == pytest.approx([end["lon"], end["lat"]])
    pts = [(c[1], c[0]) for c in coords]

    grid = GebcoConnector().load()
    assert grid is not None
    lat_edges, lon_edges = _edges(grid.lats), _edges(grid.lons)
    crossings = [
        (a, b) for a, b in zip(pts[:-1], pts[1:])
        if _segment_hits_land(a[0], a[1], b[0], b[1], lat_edges, lon_edges, grid.elevation)
    ]
    assert crossings == [], f"{label} crossed land cells"
    zones = load_zones(REAL_DATA / "geofences" / "zones.geojson")
    active, _ = split_by_time(zones, parse_ist(WHEN))
    assert active
    assert violating_segments(active, pts) == [], f"{label} crossed active zones"
    assert out["distance_km"] > 0
    assert DRAFT_NOTE in " ".join(out["limitations"])
    assert out["cost_breakdown"]["current_penalty"] == 0.0
    # Tool timeout is 8 s; expected runtime on the dev machine is well under 3 s.
    assert elapsed < 8.0, f"{label} route took {elapsed:.2f}s"


@pytest.mark.parametrize("name,city", [
    ("Mumbai", {"lat": 18.94, "lon": 72.83}),
    ("Ratnagiri", {"lat": 16.99, "lon": 73.30}),
])
def test_real_gazetteer_city_points_are_snapped_to_sea_with_disclosure(real_fixtures, name, city):
    """C1: real city points on land move to the nearest sea cell within 15 km and say so."""
    out = tools.compute_route(start=city, end={"lat": 15.30, "lon": 73.80}, time=WHEN)
    assert contract_errors("RouteOutput", out) == []
    assert out["status"] == "ok", (name, out["reason"])
    assert out["path"] is not None
    first = out["path"]["coordinates"][0]
    moved = (first[1], first[0])
    original = (city["lat"], city["lon"])
    assert moved != pytest.approx(original)
    dist = float(haversine_km(original[0], original[1], moved[0], moved[1]))
    assert 0.0 < dist <= 15.0
    grid = GebcoConnector().load()
    assert grid is not None
    lat_edges, lon_edges = _edges(grid.lats), _edges(grid.lons)
    cell = _point_cell(moved[0], moved[1], lat_edges, lon_edges)
    assert cell is not None and grid.elevation[cell] < 0.0
    zones = load_zones(REAL_DATA / "geofences" / "zones.geojson")
    assert not any(z.geometry.intersects(Point(moved[1], moved[0])) for z in zones)
    for text in (out["reason"], " ".join(out["limitations"])):
        assert f"({original[0]:.4f}, {original[1]:.4f})" in text
        assert f"({moved[0]:.4f}, {moved[1]:.4f})" in text
        assert f"{dist:.2f} km away" in text
        assert "not an official harbour or departure point" in text
    assert DRAFT_NOTE in out["reason"] and DRAFT_NOTE in out["limitations"]
    assert out["disclaimer"] == DISCLAIMER
    assert out["cost_breakdown"]["current_penalty"] == 0.0


@pytest.mark.parametrize("label,query,start,city_end", [
    ("Mumbai-Goa", "Route from Mumbai to Goa tomorrow 6 AM",
     ("Mumbai", {"lat": 18.94, "lon": 72.83}),
     ("Goa", {"lat": 15.30, "lon": 73.90})),
    ("Mumbai-Ratnagiri", "Route from Mumbai to Ratnagiri tomorrow 6 AM",
     ("Mumbai", {"lat": 18.94, "lon": 72.83}),
     ("Ratnagiri", {"lat": 16.99, "lon": 73.30})),
], ids=["Mumbai-Goa", "Mumbai-Ratnagiri"])
def test_real_chat_city_routes_snap_zero_crossings_deterministic_under_3s(
        real_fixtures, monkeypatch, label, query, start, city_end):
    """C1: real chat city routes return snapped paths with zero land/zone crossings."""
    _activate(REAL_DATA, monkeypatch)
    monkeypatch.setattr(settings, "demo_now_ist", integration_demo_now_ist())
    # Warm the process caches once (steady-state target is < 3 s; cold first tool call is also < 3 s).
    tools.compute_route(start={"lat": 18.93, "lon": 72.78}, end={"lat": 15.30, "lon": 73.80}, time=WHEN)
    t0 = time.perf_counter()
    resp = asyncio.run(handle_query(QueryRequest(query=query, language="en")))
    elapsed = time.perf_counter() - t0
    data = json.loads(resp.model_dump_json())
    route_layers = [layer for layer in data["map_layers"] if layer.get("type") == "route"]
    assert len(route_layers) == 1
    route = route_layers[0]["data"]
    assert contract_errors("RouteOutput", route) == []
    assert route["status"] == "ok", (label, route["reason"])
    assert route["path"] is not None and len(route["path"]["coordinates"]) >= 2
    assert route["disclaimer"] == DISCLAIMER and DRAFT_NOTE in " ".join(route["limitations"])
    assert elapsed < 3.0, f"{label} chat route took {elapsed:.2f}s"

    coords = route["path"]["coordinates"]
    endpoints = [(start[0], start[1], (coords[0][1], coords[0][0])),
                 (city_end[0], city_end[1], (coords[-1][1], coords[-1][0]))]
    grid = GebcoConnector().load()
    assert grid is not None
    lat_edges, lon_edges = _edges(grid.lats), _edges(grid.lons)
    zones = load_zones(REAL_DATA / "geofences" / "zones.geojson")
    reason_text = route["reason"]
    limits_text = " ".join(route["limitations"])
    for name, city, reached in endpoints:
        original = (city["lat"], city["lon"])
        orig_cell = _point_cell(original[0], original[1], lat_edges, lon_edges)
        assert orig_cell is not None
        if grid.elevation[orig_cell] >= 0.0:
            assert reached != pytest.approx(original)
            dist = float(haversine_km(original[0], original[1], reached[0], reached[1]))
            assert 0.0 < dist <= 15.0
            cell = _point_cell(reached[0], reached[1], lat_edges, lon_edges)
            assert cell is not None and grid.elevation[cell] < 0.0
            assert not any(z.geometry.intersects(Point(reached[1], reached[0])) for z in zones)
            for text in (reason_text, limits_text):
                assert f"({original[0]:.4f}, {original[1]:.4f})" in text
                assert f"({reached[0]:.4f}, {reached[1]:.4f})" in text
                assert f"{dist:.2f} km away" in text
                assert "not an official harbour or departure point" in text
        else:
            assert reached == pytest.approx(original)

    pts = [(c[1], c[0]) for c in coords]
    land_crossings = [
        (a, b) for a, b in zip(pts[:-1], pts[1:])
        if _segment_hits_land(a[0], a[1], b[0], b[1], lat_edges, lon_edges, grid.elevation)
    ]
    assert land_crossings == [], f"{label} crossed land cells"
    active, _ = split_by_time(zones, parse_ist(route["inputs_used"]["time"]))
    assert len(active) == 128
    assert violating_segments(active, pts) == [], f"{label} crossed active zones"

    # Determinism: the same route call from the chat layer inputs matches the chat layer.
    direct = tools.compute_route(**route["inputs_used"])
    a, b = copy.deepcopy(route), copy.deepcopy(direct)
    assert a["status"] == "ok" and b["status"] == "ok"
    a.pop("computed_at"), b.pop("computed_at")
    assert a == b
