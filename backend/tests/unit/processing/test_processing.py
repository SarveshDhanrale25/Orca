from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.processing import normaliser as n
from app.processing.point_extractor import haversine_km, nearest_time, sample_point


def test_current_direction_is_toward_north_clockwise():
    assert n.speed_dir_toward(1, 0) == (1.0, 90.0)       # flows east
    assert n.speed_dir_toward(0, 1)[1] == 0.0            # flows north
    assert n.speed_dir_toward(-1, 0)[1] == 270.0         # flows west
    assert n.speed_dir_toward(0, -1)[1] == 180.0         # flows south
    speed, direction = n.speed_dir_toward(0.3, 0.4)
    assert round(speed, 6) == 0.5 and round(direction, 2) == 36.87


def test_still_water_has_no_direction():
    assert n.speed_dir_toward(0, 0) == (0.0, None)


def test_times_become_ist_with_offset():
    assert n.ist_iso(n.utc_from_naive_iso("2026-12-06T00:00")) == "2026-12-06T05:30:00+05:30"
    assert n.ist_iso(n.utc_from_numpy(np.datetime64("2026-12-06T06:00"))) == "2026-12-06T11:30:00+05:30"


def test_only_ist_input_is_accepted():
    assert n.parse_ist("2026-12-06T11:30:00+05:30").hour == 11
    for bad in ("2026-12-06T06:00:00Z", "2026-12-06T11:30:00", "2026-12-06T11:30:00+00:00"):
        with pytest.raises(ValueError):
            n.parse_ist(bad)


def test_units_and_clean():
    assert n.metres_to_km(9380) == 9.38
    assert n.clean(float("nan")) is None and n.clean(None) is None and n.clean(1.23456789) == 1.2346


def test_haversine_one_degree_is_about_111_km():
    assert 110 < float(haversine_km(18.0, 72.0, 19.0, 72.0)) < 112


def test_nearest_time_respects_tolerance():
    utc = timezone.utc
    times = [datetime(2026, 12, 6, h, tzinfo=utc) for h in (0, 3, 6)]
    assert nearest_time(times, datetime(2026, 12, 6, 4, tzinfo=utc), 90) == (1, -60.0)
    assert nearest_time(times, datetime(2026, 12, 7, 0, tzinfo=utc), 90) is None


def _grid():
    lats, lons = np.array([18.0, 18.1, 18.2]), np.array([72.0, 72.1, 72.2])
    f = np.ones((3, 3))
    f[:, 2] = np.nan                                     # east column = land
    return lats, lons, {"a": f.copy(), "b": f.copy()}


def test_ocean_point_is_not_snapped():
    s = sample_point(*_grid(), 18.1, 72.0, 15)
    assert s and not s.snapped and s.distance_km < 1


def test_land_point_snaps_to_nearest_ocean_cell():
    s = sample_point(*_grid(), 18.1, 72.2, 15)           # exactly on a NaN cell
    assert s.snapped and s.lon == 72.1 and 10 < s.distance_km < 12


def test_too_far_from_ocean_or_outside_grid_gives_none():
    assert sample_point(*_grid(), 18.1, 72.2, 5) is None
    assert sample_point(*_grid(), 25.0, 72.0, 15) is None


def test_all_variables_must_be_valid_in_the_same_cell():
    lats, lons, fields = _grid()
    fields["b"][1, 1] = np.nan                           # b is missing where a is fine
    s = sample_point(lats, lons, fields, 18.1, 72.1, 15)
    assert s.snapped and (s.lat, s.lon) != (18.1, 72.1)
