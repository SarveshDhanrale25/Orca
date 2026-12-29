"""Tests for the pure deterministic A* route engine (W2, Gate F policy).

Why these matter: the route tool draws a line on the map that fishermen may
trust. These tests prove the pure engine:
- blocks land where GEBCO elevation >= 0 m (including exact 0 and unknown),
- excludes active zones (also between cell centres and at zone edges),
- does not cut a land corner diagonally,
- applies ONLY the approved risk YAML point bands to wave/wind cost,
- never turns missing wave/wind values into a penalty,
- counts severe cells so the tool can warn FIRST,
- is deterministic and admissible (straight-line km heuristic).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml
from shapely.geometry import Point, box

from app.engines.distance_engine import great_circle_km
from app.engines.geofence_engine import Zone, violating_segments
from app.engines.route_astar import (
    ENDPOINT_SNAP_MAX_KM,
    RouteRuleError,
    _edges,
    _segment_hits_land,
    band_points,
    plan_route,
    severe_points,
    snap_land_endpoint,
)
from app.processing.point_extractor import haversine_km

ROOT = Path(__file__).resolve().parents[4]
RULES = ROOT / "backend" / "app" / "engines" / "rules"


@pytest.fixture(scope="module")
def rules() -> dict:
    return yaml.safe_load((RULES / "risk_thresholds.yaml").read_text(encoding="utf-8"))


def _grid(nlat=41, nlon=41, lat0=14.0, lon0=73.0, step=0.02):
    lats = np.round(lat0 + step * np.arange(nlat), 5)
    lons = np.round(lon0 + step * np.arange(nlon), 5)
    elev = np.full((nlat, nlon), -10.0, dtype="float64")
    return lats, lons, elev


def _zero_hazards(elev):
    shape = elev.shape
    return np.zeros(shape, dtype="float64"), np.zeros(shape, dtype="float64")


def _no_land_crossings(path, lats, lons, elevation):
    lat_edges, lon_edges = _edges(np.asarray(lats, dtype=float)), _edges(np.asarray(lons, dtype=float))
    return [
        (a, b) for a, b in zip(path[:-1], path[1:])
        if _segment_hits_land(a[0], a[1], b[0], b[1], lat_edges, lon_edges, elevation)
    ]


# ---------- land and zone exclusion ----------

def test_island_detour_avoids_land_and_is_longer(rules):
    lats, lons, elev = _grid()
    land = ((lats[:, None] >= 14.36) & (lats[:, None] <= 14.44) &
            (lons[None, :] >= 73.36) & (lons[None, :] <= 73.44))
    elev[land] = 5.0
    wave, wind = _zero_hazards(elev)
    start, end = (14.2, 73.2), (14.6, 73.6)
    res = plan_route(start, end, lats, lons, elev, wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    path = res["path_latlon"]
    assert res["distance_km"] > great_circle_km(*start, *end) * 1.05
    assert _no_land_crossings(path, lats, lons, elev) == []
    assert violating_segments([], path) == []


def test_blocked_zone_causes_detour_and_zero_zone_crossings(rules):
    lats, lons, elev = _grid()
    wave, wind = _zero_hazards(elev)
    start, end = (14.2, 73.2), (14.6, 73.6)
    straight = great_circle_km(*start, *end)
    free = plan_route(start, end, lats, lons, elev, wave_raw=wave, wind_raw=wind, rules=rules)
    zone = Zone("z_block", "Central closure", "restricted", "Test authority", None,
                box(73.36, 14.36, 73.44, 14.44))
    res = plan_route(start, end, lats, lons, elev, active_zones=[zone],
                     wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    assert res["active_zone_count"] == 1
    assert res["distance_km"] > straight and res["distance_km"] > free["distance_km"]
    assert violating_segments([zone], res["path_latlon"]) == []
    assert _no_land_crossings(res["path_latlon"], lats, lons, elev) == []


@pytest.mark.parametrize("value,code", [
    (0.0, "start_land"),      # Gate F: elevation >= 0 m is blocked (exact 0 included)
    (5.0, "start_land"),
    (float("nan"), "start_land"),  # unknown elevation is blocked, never guessed as water
])
def test_start_on_blocked_cell_is_rejected(rules, value, code):
    lats, lons, elev = _grid()
    elev[10, 10] = value
    res = plan_route((float(lats[10]), float(lons[10])), (14.7, 73.7), lats, lons, elev, rules=rules)
    assert res["ok"] is False and res["code"] == code


def test_end_on_land_is_rejected(rules):
    lats, lons, elev = _grid()
    elev[30, 30] = 3.0
    res = plan_route((14.2, 73.2), (float(lats[30]), float(lons[30])), lats, lons, elev, rules=rules)
    assert res["ok"] is False and res["code"] == "end_land"


def test_start_and_end_inside_active_zone_are_rejected(rules):
    lats, lons, elev = _grid()
    start_zone = Zone("z_start", "Start closure", "restricted", "Test authority", None,
                      box(73.15, 14.15, 73.25, 14.25))
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, active_zones=[start_zone],
                     rules=rules)
    assert res["ok"] is False and res["code"] == "start_zone"
    end_zone = Zone("z_end", "End closure", "protected_area", "Test authority", None,
                    box(73.55, 14.55, 73.65, 14.65))
    res2 = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, active_zones=[end_zone],
                      rules=rules)
    assert res2["ok"] is False and res2["code"] == "end_zone"


def test_zone_edge_counts_as_inside(rules):
    lats, lons, elev = _grid()
    zone = Zone("z_edge", "Edge closure", "restricted", "Test authority", None,
                box(73.2, 14.2, 73.3, 14.3))
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, active_zones=[zone],
                     rules=rules)
    assert res["ok"] is False and res["code"] == "start_zone"


def test_unreachable_when_land_wall_separates_points(rules):
    lats, lons, elev = _grid()
    wall = lats == 14.5
    elev[wall, :] = 10.0
    res = plan_route((14.2, 73.2), (14.8, 73.8), lats, lons, elev, rules=rules)
    assert res["ok"] is False and res["code"] == "unreachable"
    assert "No continuous water route" in res["detail"]


def test_outside_grid_endpoints_are_rejected(rules):
    lats, lons, elev = _grid()
    res = plan_route((10.0, 73.0), (14.2, 73.2), lats, lons, elev, rules=rules)
    assert res["ok"] is False and res["code"] == "start_outside_grid"
    res2 = plan_route((14.2, 73.2), (20.0, 73.2), lats, lons, elev, rules=rules)
    assert res2["ok"] is False and res2["code"] == "end_outside_grid"


# ---------- corner clipping between cells ----------

def test_segment_clipping_land_corner_is_detected():
    lats = np.array([14.0, 14.02, 14.04])
    lons = np.array([73.0, 73.02, 73.04])
    lat_edges, lon_edges = _edges(lats), _edges(lons)
    elev = np.full((3, 3), -10.0)
    elev[1, 1] = 5.0
    # Diagonal from the centre of (row 1, col 0) to (row 2, col 1) touches the
    # shared corner of the land cell (row 1, col 1) without either endpoint
    # being inside that cell.
    assert _segment_hits_land(14.02, 73.00, 14.04, 73.02, lat_edges, lon_edges, elev) is True
    # A clear horizontal segment in water is not flagged.
    assert _segment_hits_land(14.00, 73.00, 14.00, 73.04, lat_edges, lon_edges, elev) is False
    # A segment on the land cell itself is flagged.
    assert _segment_hits_land(14.02, 73.02, 14.02, 73.04, lat_edges, lon_edges, elev) is True
    # Unknown elevation (NaN) is also treated as blocked.
    elev[1, 1] = np.nan
    assert _segment_hits_land(14.02, 73.00, 14.04, 73.02, lat_edges, lon_edges, elev) is True


def test_astar_does_not_cut_diagonal_land_corner(rules):
    lats = np.array([14.0, 14.02, 14.04])
    lons = np.array([73.0, 73.02, 73.04])
    elev = np.full((3, 3), -10.0)
    elev[1, 1] = 5.0
    start, end = (14.02, 73.00), (14.04, 73.02)
    res = plan_route(start, end, lats, lons, elev, rules=rules)
    assert res["ok"] is True
    path = res["path_latlon"]
    assert len(path) >= 3
    assert _no_land_crossings(path, lats, lons, elev) == []
    # Direct diagonal length would be the hypot of one vertical + one horizontal
    # cell spacing; the route must be longer because it cannot cross the corner.
    straight = great_circle_km(*start, *end)
    assert res["distance_km"] > straight


# ---------- approved risk-YAML penalty policy ----------

def test_wave_band_points_read_approved_yaml(rules):
    assert band_points(1.25, "wave_height_m", rules) == 0
    assert band_points(1.26, "wave_height_m", rules) == 25
    assert band_points(2.5, "wave_height_m", rules) == 25
    assert band_points(4.0, "wave_height_m", rules) == 50
    assert band_points(4.01, "wave_height_m", rules) == 75
    assert np.isnan(band_points(float("nan"), "wave_height_m", rules))
    assert severe_points(rules) == 75


def test_wind_band_points_use_wind_speed_kt_key_and_yaml_conversion(rules):
    # 10 m/s = 19.44 kt -> moderate (17-<28 kt) = 25 points; 35 m/s = 68 kt severe.
    assert band_points(10.0, "wind_speed_kt", rules) == 25
    assert band_points(8.0, "wind_speed_kt", rules) == 0        # 15.5 kt < 17 kt
    assert band_points(35.0, "wind_speed_kt", rules) == 75
    with pytest.raises(RouteRuleError):
        band_points(10.0, "wind_speed_ms", rules)               # YAML key is wind_speed_kt


def test_cost_breakdown_matches_gate_f_formula(rules):
    lats, lons, elev = _grid()
    wave = np.full(elev.shape, 1.3)       # moderate wave = 25 points
    wind = np.full(elev.shape, 10.0)      # 10 m/s = 19.44 kt -> moderate = 25 points
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                     wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    d = res["distance_km"]
    assert res["wave_penalty"] == pytest.approx(d * 25 / 100.0)
    assert res["hazard_penalty"] == pytest.approx(d * 25 / 100.0)
    assert res["current_penalty"] == 0.0
    assert res["total"] == pytest.approx(d * 1.5)
    assert res["severe_wave_count"] == 0 and res["severe_wind_count"] == 0
    assert res["missing_wave_nodes"] == 0 and res["missing_wind_nodes"] == 0


def test_current_penalty_is_always_zero(rules):
    lats, lons, elev = _grid()
    wave = np.full(elev.shape, 4.5)       # severe 75
    wind = np.full(elev.shape, 35.0)      # severe 75
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                     wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    assert res["current_penalty"] == 0.0
    assert res["wave_penalty"] == pytest.approx(res["distance_km"] * 0.75)
    assert res["hazard_penalty"] == pytest.approx(res["distance_km"] * 0.75)
    assert res["total"] == pytest.approx(res["distance_km"] * 2.5)


def test_missing_wave_and_wind_are_not_penalised_and_are_counted(rules):
    lats, lons, elev = _grid()
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, rules=rules)
    assert res["ok"] is True
    assert res["wave_penalty"] == 0.0 and res["hazard_penalty"] == 0.0
    assert res["total"] == pytest.approx(res["distance_km"])
    assert res["missing_wave_nodes"] == res["node_count"] > 0
    assert res["missing_wind_nodes"] == res["node_count"]
    # NaN cells count as missing, not as zero-severe and not as a penalty.
    wave = np.full(elev.shape, np.nan)
    wind = np.full(elev.shape, 5.0)
    res2 = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                      wave_raw=wave, wind_raw=wind, rules=rules)
    assert res2["wave_penalty"] == 0.0 and res2["hazard_penalty"] == 0.0
    assert res2["missing_wave_nodes"] == res2["node_count"]
    assert res2["missing_wind_nodes"] == 0


def test_severe_cells_are_counted(rules):
    lats, lons, elev = _grid()
    wave = np.full(elev.shape, 4.5)
    wind = np.full(elev.shape, 5.0)
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                     wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    assert res["severe_wave_count"] == res["node_count"] > 0
    assert res["severe_wind_count"] == 0
    wave_low = np.full(elev.shape, 0.8)
    wind_severe = np.full(elev.shape, 35.0)
    res2 = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                      wave_raw=wave_low, wind_raw=wind_severe, rules=rules)
    assert res2["severe_wave_count"] == 0
    assert res2["severe_wind_count"] == res2["node_count"] > 0


def test_route_prefers_lower_penalty_side_only_when_detour_is_worth_it(rules):
    """Cost uses approved points: a moderate band on one half makes it avoid that half if cheap."""
    lats, lons, elev = _grid()
    wave = np.full(elev.shape, 0.5)
    # East half of the grid (lon > 73.4) has moderate waves; start/end are south/north.
    east = lons[None, :] > 73.4
    wave[:, east[0]] = 1.5
    wind = np.zeros(elev.shape)
    res = plan_route((14.05, 73.4), (14.70, 73.4), lats, lons, elev,
                     wave_raw=wave, wind_raw=wind, rules=rules)
    assert res["ok"] is True
    # Path stays west of the moderate band where possible; penalty is small.
    assert res["wave_penalty"] < res["distance_km"] * 0.25


# ---------- C1: land endpoint snapping (pure helper) ----------

def _land_block(lats, lons, elev, lat=14.2, lon=73.2, half=1):
    i = int(np.argmin(np.abs(lats - lat)))
    j = int(np.argmin(np.abs(lons - lon)))
    elev[i - half:i + half + 1, j - half:j + half + 1] = 10.0
    return i, j


def _expected_snap(lats, lons, elev, lat, lon, zones=(), max_km=ENDPOINT_SNAP_MAX_KM):
    lat_idx, lon_idx = np.nonzero((np.isfinite(elev)) & (elev < 0.0))
    best = None
    for a, b in zip(lat_idx, lon_idx):
        la, lo = float(lats[a]), float(lons[b])
        d = float(haversine_km(lat, lon, la, lo))
        if d > max_km:
            continue
        if any(z.geometry.intersects(Point(lo, la)) for z in zones):
            continue
        key = (d, int(a), int(b))
        if best is None or key < best[0]:
            best = (key, (la, lo), d)
    return best


def test_snap_land_endpoint_moves_to_nearest_sea_cell_deterministically():
    lats, lons, elev = _grid()
    i, j = _land_block(lats, lons, elev)
    lat, lon = float(lats[i]), float(lons[j])
    assert snap_land_endpoint(lat, lon, lats, lons, elev)["moved"] is True
    first = snap_land_endpoint(lat, lon, lats, lons, elev)
    second = snap_land_endpoint(lat, lon, lats, lons, elev)
    assert first == second
    assert first["code"] is None and first["moved"] is True
    assert first["original"] == (lat, lon)
    expected = _expected_snap(lats, lons, elev, lat, lon)
    assert first["point"] == pytest.approx(expected[1])
    assert first["distance_km"] == pytest.approx(expected[2])
    assert first["distance_km"] <= ENDPOINT_SNAP_MAX_KM == 15.0
    la, lo = first["point"]
    assert (la, lo) != (lat, lon)
    assert float(elev[int(np.argmin(np.abs(lats - la))), int(np.argmin(np.abs(lons - lo)))]) < 0.0


def test_snap_land_endpoint_skips_sea_cells_inside_any_zone():
    lats, lons, elev = _grid()
    i, j = _land_block(lats, lons, elev)
    lat, lon = float(lats[i]), float(lons[j])
    # Cover the nearest (east/west tie-break) water cell with an official-style zone.
    nearest_free = snap_land_endpoint(lat, lon, lats, lons, elev)["point"]
    zone_geom = box(nearest_free[1] - 0.0005, nearest_free[0] - 0.0005,
                    nearest_free[1] + 0.0005, nearest_free[0] + 0.0005)
    zone = Zone("c1_zone", "C1 test zone", "restricted", "Test authority", None, zone_geom)
    res = snap_land_endpoint(lat, lon, lats, lons, elev, [zone])
    assert res["moved"] is True
    assert res["point"] != nearest_free
    assert not zone_geom.intersects(Point(res["point"][1], res["point"][0]))
    expected = _expected_snap(lats, lons, elev, lat, lon, zones=[zone])
    assert res["point"] == pytest.approx(expected[1])
    assert res["distance_km"] == pytest.approx(expected[2])
    assert res["distance_km"] >= snap_land_endpoint(lat, lon, lats, lons, elev)["distance_km"]


def test_snap_land_endpoint_leaves_water_and_outside_grid_unchanged():
    lats, lons, elev = _grid()
    water = (float(lats[0]), float(lons[0]))
    res = snap_land_endpoint(*water, lats, lons, elev)
    assert res["moved"] is False and res["code"] is None
    assert res["point"] == water and res["distance_km"] == 0.0
    outside = (float(lats[-1]) + 1.0, float(lons[-1]) + 1.0)
    out = snap_land_endpoint(*outside, lats, lons, elev)
    assert out["moved"] is False and out["code"] == "outside_grid"
    assert out["point"] == outside


def test_snap_land_endpoint_respects_max_km_and_reports_no_sea():
    lats, lons, elev = _grid()
    i, j = _land_block(lats, lons, elev)
    lat, lon = float(lats[i]), float(lons[j])
    free = snap_land_endpoint(lat, lon, lats, lons, elev)
    too_far = snap_land_endpoint(lat, lon, lats, lons, elev, max_km=free["distance_km"] - 0.01)
    assert too_far["moved"] is False and too_far["code"] == "no_sea_within_range"
    assert too_far["point"] is None and too_far["distance_km"] is None
    at_limit = snap_land_endpoint(lat, lon, lats, lons, elev, max_km=free["distance_km"])
    assert at_limit["moved"] is True and at_limit["point"] == free["point"]
    all_land = np.full(elev.shape, 30.0)
    none = snap_land_endpoint(lat, lon, lats, lons, all_land)
    assert none["moved"] is False and none["code"] == "no_sea_within_range" and none["point"] is None
    with pytest.raises(ValueError):
        snap_land_endpoint(lat, lon, lats, lons, elev, max_km=0.0)


# ---------- determinism, input safety, errors ----------

def test_plan_route_is_deterministic(rules):
    lats, lons, elev = _grid()
    wave = np.full(elev.shape, 1.3)
    wind = np.full(elev.shape, 10.0)
    kwargs = dict(wave_raw=wave.copy(), wind_raw=wind.copy(), rules=rules)
    a = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, **kwargs)
    b = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, **kwargs)
    assert a == b
    # Unknown columns are not mutated.
    assert np.all(wave == 1.3) and np.all(wind == 10.0)


def test_identical_start_end_returns_zero_length_path(rules):
    lats, lons, elev = _grid()
    res = plan_route((14.2, 73.2), (14.2, 73.2), lats, lons, elev, rules=rules)
    assert res["ok"] is True and res["distance_km"] == 0.0 and res["total"] == 0.0
    assert res["path_latlon"] == [(14.2, 73.2), (14.2, 73.2)]


def test_bad_grid_or_rule_input_raises(rules):
    lats, lons, elev = _grid()
    with pytest.raises(ValueError):
        plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev[:-1, :], rules=rules)
    with pytest.raises(ValueError):
        plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev,
                   wave_raw=np.zeros((2, 2)), rules=rules)
    with pytest.raises(RouteRuleError):
        plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, rules=None)
    bad_rules = {"score_to_level": rules["score_to_level"], "factors": {}}
    with pytest.raises(RouteRuleError):
        plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, rules=bad_rules)


def test_distance_is_sum_of_great_circle_segments_and_heuristic_is_admissible(rules):
    lats, lons, elev = _grid()
    res = plan_route((14.2, 73.2), (14.6, 73.6), lats, lons, elev, rules=rules)
    assert res["ok"] is True
    total = sum(great_circle_km(a[0], a[1], b[0], b[1])
                for a, b in zip(res["path_latlon"][:-1], res["path_latlon"][1:]))
    assert res["distance_km"] == pytest.approx(total, rel=1e-12)
    straight = great_circle_km(14.2, 73.2, 14.6, 73.6)
    assert res["total"] >= straight - 1e-9
