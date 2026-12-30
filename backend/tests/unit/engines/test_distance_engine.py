"""Tests for the pure spherical distance engine (T5).

Known hand-checkable values, edge cases (zero length, antipodal, antimeridian,
poles) and fixed-seed property checks (symmetry, triangle inequality,
destination round-trip). No tools are involved in T5.
"""
import math
import random

import pytest

from app.engines import distance_engine as de
from app.processing.point_extractor import EARTH_RADIUS_KM, haversine_km

MUMBAI = (18.9388, 72.8354)
GOA = (15.4989, 73.8278)


# ---------------- constants and units ----------------

def test_earth_radius_constants_and_degree_length():
    assert de.EARTH_RADIUS_KM == EARTH_RADIUS_KM == 6371.0088
    assert de.NM_IN_KM == 1.852                       # exact international nautical mile
    assert de.DEGREE_KM == pytest.approx(111.1950802335, rel=1e-12)


def test_km_nm_conversions_use_exact_1_852():
    assert de.nm_to_km(1.0) == 1.852
    assert de.nm_to_km(1000.0) == 1852.0
    assert de.km_to_nm(de.nm_to_km(1.0)) == pytest.approx(1.0, rel=1e-15)
    assert de.km_to_nm(de.NM_IN_KM) == 1.0
    assert de.nm_to_km(0) == 0.0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), "1", None, True, False])
def test_unit_conversions_reject_non_finite_or_non_numeric(bad):
    with pytest.raises(ValueError):
        de.km_to_nm(bad)
    with pytest.raises(ValueError):
        de.nm_to_km(bad)


# ---------------- great-circle distance ----------------

def test_one_degree_of_latitude_is_111_195_km():
    d = de.great_circle_km(18.0, 72.0, 19.0, 72.0)
    assert d == pytest.approx(111.1950802335, rel=1e-9)
    assert de.great_circle_nm(18.0, 72.0, 19.0, 72.0) == pytest.approx(d / 1.852, rel=1e-12)


def test_one_degree_of_longitude_shrinks_with_latitude():
    at_equator = de.great_circle_km(0.0, 72.0, 0.0, 73.0)
    at_18n = de.great_circle_km(18.0, 72.0, 18.0, 73.0)
    assert at_equator == pytest.approx(de.DEGREE_KM, rel=1e-9)
    assert at_18n == pytest.approx(105.7527, abs=0.001)
    assert at_18n < at_equator


def test_mumbai_to_goa_known_distance_and_bearing():
    km = de.great_circle_km(*MUMBAI, *GOA)
    assert km == pytest.approx(396.7517, abs=0.001)       # ~396.75 km great-circle
    assert de.great_circle_nm(*MUMBAI, *GOA) == pytest.approx(214.2288, abs=0.001)
    assert de.initial_bearing_deg(*MUMBAI, *GOA) == pytest.approx(164.444, abs=0.01)   # SSE
    assert de.great_circle_km(*GOA, *MUMBAI) == pytest.approx(km, rel=1e-12)           # symmetric


def test_zero_length_distance_and_undefined_bearing():
    assert de.great_circle_km(18.5, 72.0, 18.5, 72.0) == 0.0
    assert de.great_circle_nm(18.5, 72.0, 18.5, 72.0) == 0.0
    assert de.initial_bearing_deg(18.5, 72.0, 18.5, 72.0) is None
    # 180 and -180 are the same physical meridian.
    assert de.great_circle_km(0.0, 180.0, 0.0, -180.0) == pytest.approx(0.0, abs=1e-9)
    assert de.initial_bearing_deg(0.0, 180.0, 0.0, -180.0) is None
    # A pole is one point regardless of longitude.
    assert de.great_circle_km(90.0, 0.0, 90.0, 120.0) == pytest.approx(0.0, abs=1e-9)
    assert de.initial_bearing_deg(90.0, 0.0, 90.0, 120.0) is None


def test_antipodal_distance_is_half_circumference_and_bearing_is_undefined():
    half_circumference = math.pi * EARTH_RADIUS_KM
    assert de.great_circle_km(18.0, 72.0, -18.0, -108.0) == pytest.approx(half_circumference, abs=1e-3)
    assert de.great_circle_km(0.0, 0.0, 0.0, 180.0) == pytest.approx(half_circumference, abs=1e-3)
    assert de.initial_bearing_deg(18.0, 72.0, -18.0, -108.0) is None
    assert de.initial_bearing_deg(0.0, 0.0, 0.0, 180.0) is None
    # No NaN from round-off: haversine clamps a to 1.
    assert not math.isnan(float(haversine_km(18.0, 72.0, -18.0, -108.0)))


def test_antimeridian_uses_the_short_way_round():
    short = de.great_circle_km(18.0, 179.5, 18.0, -179.5)
    assert short == pytest.approx(de.great_circle_km(18.0, 0.0, 18.0, 1.0), rel=1e-9)   # 1 degree span
    assert short == pytest.approx(105.7527, abs=0.001)
    assert de.initial_bearing_deg(18.0, 179.5, 18.0, -179.5) == pytest.approx(
        de.initial_bearing_deg(18.0, 0.0, 18.0, 1.0), abs=1e-9)


# ---------------- initial bearing ----------------

def test_initial_bearing_cardinal_quadrants():
    assert de.initial_bearing_deg(0.0, 0.0, 1.0, 0.0) == pytest.approx(0.0, abs=1e-12)      # north
    assert de.initial_bearing_deg(0.0, 0.0, 0.0, 1.0) == pytest.approx(90.0, abs=1e-12)     # east
    assert de.initial_bearing_deg(0.0, 0.0, -1.0, 0.0) == pytest.approx(180.0, abs=1e-12)   # south
    assert de.initial_bearing_deg(0.0, 0.0, 0.0, -1.0) == pytest.approx(270.0, abs=1e-12)   # west
    assert de.initial_bearing_deg(18.0, 72.0, 17.0, 72.0) == pytest.approx(180.0, abs=1e-12)


def test_initial_bearing_intercardinal_quadrants():
    north_east = de.initial_bearing_deg(18.0, 72.0, 19.0, 73.0)
    south_east = de.initial_bearing_deg(18.0, 72.0, 17.0, 73.0)
    south_west = de.initial_bearing_deg(18.0, 72.0, 17.0, 71.0)
    north_west = de.initial_bearing_deg(18.0, 72.0, 19.0, 71.0)
    assert 0.0 < north_east < 90.0
    assert 90.0 < south_east < 180.0
    assert 180.0 < south_west < 270.0
    assert 270.0 < north_west < 360.0
    # A great circle due east from 18N starts slightly poleward of 90 degrees.
    due_east_arc = de.initial_bearing_deg(18.0, 72.0, 18.0, 73.0)
    assert 85.0 < due_east_arc < 90.0


# ---------------- destination point ----------------

def test_destination_point_one_degree_arc_cardinal_directions():
    assert de.destination_point(18.0, 72.0, 0.0, de.DEGREE_KM) == pytest.approx((19.0, 72.0), abs=1e-9)
    assert de.destination_point(0.0, 0.0, 90.0, de.DEGREE_KM) == pytest.approx((0.0, 1.0), abs=1e-9)
    assert de.destination_point(18.0, 72.0, 180.0, de.DEGREE_KM) == pytest.approx((17.0, 72.0), abs=1e-9)
    assert de.destination_point(0.0, 0.0, 270.0, de.DEGREE_KM) == pytest.approx((0.0, -1.0), abs=1e-9)
    assert de.destination_point(0.0, 0.0, 180.0, de.DEGREE_KM) == pytest.approx((-1.0, 0.0), abs=1e-9)


def test_destination_point_zero_distance_returns_exact_input():
    assert de.destination_point(18.123456, 72.987654, 225.0, 0.0) == (18.123456, 72.987654)
    assert de.destination_point(0.0, -180.0, 10.0, 0) == (0.0, -180.0)


def test_destination_point_roundtrip_distance_and_bearing():
    for bearing in (0, 30, 45, 90, 135, 180, 225, 270, 315, 359.9):
        for dist in (1.0, 50.0, 500.0):
            lat2, lon2 = de.destination_point(*MUMBAI, bearing, dist)
            assert -90.0 <= lat2 <= 90.0 and -180.0 <= lon2 < 180.0
            assert de.great_circle_km(*MUMBAI, lat2, lon2) == pytest.approx(dist, abs=1e-6)
            assert de.initial_bearing_deg(*MUMBAI, lat2, lon2) == pytest.approx(bearing, abs=1e-6)


def test_destination_point_wraps_antimeridian_and_crosses_poles():
    wrapped = de.destination_point(0.0, 179.9, 90.0, 0.2 * de.DEGREE_KM)
    assert wrapped == pytest.approx((0.0, -179.9), abs=1e-9)
    across_pole = de.destination_point(89.9, 0.0, 0.0, 0.2 * de.DEGREE_KM)
    assert across_pole[0] == pytest.approx(89.9, abs=1e-9)
    assert abs(across_pole[1]) == pytest.approx(180.0, abs=1e-9)
    assert -180.0 <= across_pole[1] < 180.0


# ---------------- path length ----------------

def test_path_length_known_values_and_nm():
    assert de.path_length_km([]) == 0.0
    assert de.path_length_km([(18.0, 72.0)]) == 0.0
    assert de.path_length_km([MUMBAI, GOA]) == pytest.approx(de.great_circle_km(*MUMBAI, *GOA), rel=1e-12)
    segment = de.great_circle_km(0.0, 0.0, 0.0, 1.0)
    assert de.path_length_km([(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]) == pytest.approx(2 * segment, rel=1e-12)
    path = [MUMBAI, (17.0, 73.0), GOA]
    assert de.path_length_nm(path) == pytest.approx(de.path_length_km(path) / 1.852, rel=1e-12)


def test_path_length_accepts_any_iterable_and_does_not_mutate():
    pts = [[18.0, 72.0], [18.5, 72.5], [19.0, 73.0]]
    before = [list(p) for p in pts]
    from_list = de.path_length_km(pts)
    from_gen = de.path_length_km(p for p in pts)
    assert from_list == from_gen and pts == before


@pytest.mark.parametrize("bad_points", [
    None,
    42,
    "not points",
    [(18.0, 72.0), (18.0, 72.0, 1.0)],
    [(18.0, 72.0), (95.0, 72.0)],
    [(18.0, 72.0), "xy"],
    [(18.0, 72.0), (float("nan"), 72.0)],
    [(18.0, 72.0), {"lat": 18.0, "lon": 72.0}],
])
def test_path_length_rejects_malformed_points(bad_points):
    with pytest.raises(ValueError):
        de.path_length_km(bad_points)


# ---------------- point to segment ----------------

def test_point_to_segment_on_segment_is_zero():
    assert de.point_to_segment_km(0.0, 5.0, 0.0, 0.0, 0.0, 10.0) == pytest.approx(0.0, abs=1e-9)
    assert de.point_to_segment_km(0.0, 0.0, 0.0, 0.0, 0.0, 10.0) == pytest.approx(0.0, abs=1e-9)   # endpoint
    assert de.point_to_segment_km(0.0, 10.0, 0.0, 0.0, 0.0, 10.0) == pytest.approx(0.0, abs=1e-12)


def test_point_to_segment_midpoint_offset_equals_latitude_distance():
    # 1 degree north of the midpoint of the equator arc (0,0)-(0,10).
    assert de.point_to_segment_km(1.0, 5.0, 0.0, 0.0, 0.0, 10.0) == pytest.approx(de.DEGREE_KM, rel=1e-9)
    assert de.point_to_segment_km(-1.0, 5.0, 0.0, 0.0, 0.0, 10.0) == pytest.approx(de.DEGREE_KM, rel=1e-9)


def test_point_to_segment_beyond_ends_uses_nearest_endpoint():
    beyond_b = de.point_to_segment_km(0.0, 15.0, 0.0, 0.0, 0.0, 10.0)
    assert beyond_b == pytest.approx(5.0 * de.DEGREE_KM, rel=1e-9)
    assert beyond_b == pytest.approx(de.great_circle_km(0.0, 10.0, 0.0, 15.0), rel=1e-12)
    behind_a = de.point_to_segment_km(0.0, -3.0, 0.0, 0.0, 0.0, 10.0)
    assert behind_a == pytest.approx(3.0 * de.DEGREE_KM, rel=1e-9)
    assert behind_a == pytest.approx(de.great_circle_km(0.0, 0.0, 0.0, -3.0), rel=1e-12)


def test_point_to_segment_high_latitude_midpoint():
    # Midpoint offset 0.2 deg north of the 18N arc (18,72)-(18,73); the great
    # circle bows slightly poleward so the distance is slightly under 22.24 km.
    d = de.point_to_segment_km(18.2, 72.5, 18.0, 72.0, 18.0, 73.0)
    assert 22.0 < d < 22.24


def test_point_to_segment_zero_length_returns_distance_to_point():
    expected = de.great_circle_km(18.0, 73.0, 18.0, 72.0)
    assert de.point_to_segment_km(18.0, 73.0, 18.0, 72.0, 18.0, 72.0) == pytest.approx(expected, rel=1e-12)
    # Same physical point written as 180 and -180 is still a zero-length segment.
    assert de.point_to_segment_km(1.0, 0.0, 0.0, 180.0, 0.0, -180.0) == pytest.approx(
        de.great_circle_km(1.0, 0.0, 0.0, 180.0), rel=1e-9)


def test_point_to_segment_antipodal_endpoints_rejected():
    with pytest.raises(ValueError, match="antipodal"):
        de.point_to_segment_km(1.0, 1.0, 0.0, 0.0, 0.0, 180.0)
    with pytest.raises(ValueError, match="antipodal"):
        de.point_to_segment_km(18.0, 72.0, 18.0, 72.0, -18.0, -108.0)


def test_point_to_segment_is_symmetric_in_endpoints():
    a = de.point_to_segment_km(18.2, 72.6, 18.0, 72.0, 18.0, 73.0)
    b = de.point_to_segment_km(18.2, 72.6, 18.0, 73.0, 18.0, 72.0)
    assert a == pytest.approx(b, rel=1e-9)


# ---------------- validation ----------------

@pytest.mark.parametrize("bad_lat,bad_lon", [
    (90.0001, 72.0), (-90.0001, 72.0), (18.0, 180.0001), (18.0, -180.0001),
    (float("nan"), 72.0), (18.0, float("inf")), ("18", 72.0), (None, 72.0), (True, 72.0),
])
def test_invalid_coordinates_raise(bad_lat, bad_lon):
    with pytest.raises(ValueError):
        de.great_circle_km(bad_lat, bad_lon, 18.0, 72.0)
    with pytest.raises(ValueError):
        de.great_circle_km(18.0, 72.0, bad_lat, bad_lon)
    with pytest.raises(ValueError):
        de.initial_bearing_deg(bad_lat, bad_lon, 18.0, 72.0)
    with pytest.raises(ValueError):
        de.destination_point(bad_lat, bad_lon, 90.0, 10.0)
    with pytest.raises(ValueError):
        de.point_to_segment_km(bad_lat, bad_lon, 18.0, 72.0, 18.0, 73.0)


def test_destination_point_invalid_distance_or_bearing_raises():
    with pytest.raises(ValueError):
        de.destination_point(18.0, 72.0, 90.0, -1.0)
    with pytest.raises(ValueError):
        de.destination_point(18.0, 72.0, float("nan"), 10.0)
    with pytest.raises(ValueError):
        de.destination_point(18.0, 72.0, "north", 10.0)
    with pytest.raises(ValueError):
        de.destination_point(18.0, 72.0, True, 10.0)


# ---------------- fixed-seed property checks ----------------

def _random_point(rng: random.Random) -> tuple[float, float]:
    # Wide global sampling (not just the ORCA box) to stress spherical math.
    return rng.uniform(-70.0, 70.0), rng.uniform(-170.0, 170.0)


def test_property_symmetry_triangle_inequality_and_path_with_fixed_seed():
    rng = random.Random(20261226)
    for _ in range(150):
        a, b, c = _random_point(rng), _random_point(rng), _random_point(rng)
        ab, ba = de.great_circle_km(*a, *b), de.great_circle_km(*b, *a)
        ac, bc = de.great_circle_km(*a, *c), de.great_circle_km(*b, *c)
        assert ab == pytest.approx(ba, abs=1e-9)
        assert abs(ab - ba) < 1e-9
        assert ac <= ab + bc + 1e-9
        assert de.path_length_km([a, b, c]) == pytest.approx(ab + bc, abs=1e-9)
        assert 0.0 <= de.great_circle_km(*a, *a) <= 1e-9
        assert de.initial_bearing_deg(*a, *a) is None


def test_property_destination_reaches_point_at_distance_and_bearing():
    rng = random.Random(20261226)
    for _ in range(120):
        start = _random_point(rng)
        bearing = rng.uniform(0.0, 360.0)
        dist = rng.uniform(1.0, 1500.0)
        lat2, lon2 = de.destination_point(*start, bearing, dist)
        assert -90.0 <= lat2 <= 90.0 and -180.0 <= lon2 < 180.0
        assert de.great_circle_km(*start, lat2, lon2) == pytest.approx(dist, abs=1e-6)
        if 0.001 < abs(lat2) < 89.999:          # bearing at a pole is degenerate
            assert de.initial_bearing_deg(*start, lat2, lon2) == pytest.approx(bearing, abs=1e-6)
        # Going back along the reverse initial bearing returns to the start.
        back_bearing = de.initial_bearing_deg(lat2, lon2, *start)
        if back_bearing is not None:
            back = de.destination_point(lat2, lon2, back_bearing, dist)
            assert de.great_circle_km(*start, *back) == pytest.approx(0.0, abs=1e-5)


def test_point_to_segment_property_never_exceeds_endpoint_distance():
    rng = random.Random(20261226)
    for _ in range(120):
        p, a, b = _random_point(rng), _random_point(rng), _random_point(rng)
        if de._antipodal(*a, *b):
            continue
        d = de.point_to_segment_km(*p, *a, *b)
        da, db = de.great_circle_km(*p, *a), de.great_circle_km(*p, *b)
        assert d >= -1e-9
        assert d <= min(da, db) + 1e-6           # nearest point on the arc no farther than endpoints
