import shutil
from datetime import datetime

from app.config import settings
from app.connectors.copernicus_marine_connector import CopernicusMarineConnector
from app.connectors.open_meteo_connector import OpenMeteoConnector
from app.fixture_clock import fixture_iso, fixture_when_ist
from app.processing.normaliser import parse_ist
from conftest import WHEN, make_copernicus

T = parse_ist(WHEN)          # 06:00 UTC on the fixture start day


def test_waves_read_with_correct_mapping_and_ist_time(data_dir):
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.0, T)
    assert g.available and g.values == {"wave_height_m": 1.2, "wave_period_s": 10.0,
                                        "wave_direction_deg": 225.0, "swell_height_m": 0.5}
    ev = g.evidence
    assert ev["valid_at"] == fixture_when_ist() and ev["is_fixture"] is True
    assert ev["source"]["source_id"] == "copernicus_marine" and ev["freshness"]["status"] == "unknown"
    assert ev["coverage"]["status"] == "full" and ev["confidence"] == "medium"
    assert len(ev["checksum_sha256"]) == 64


def test_physics_derives_current_and_keeps_temperature(data_dir):
    g = CopernicusMarineConnector().sample("physics", 18.5, 72.0, T)
    assert g.values["sea_surface_temperature_c"] == 28.6
    assert g.values["current_speed_ms"] == 0.5 and round(g.values["current_direction_deg"], 1) == 36.9


def test_chlorophyll_daily_dataset_matches_the_day(data_dir):
    g = CopernicusMarineConnector().sample("chlorophyll", 18.5, 72.0, T)
    assert g.available and abs(g.values["chlorophyll_mg_m3"] - 0.8) < 1e-6


def test_land_point_snaps_and_confidence_drops(data_dir):
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.95, T)
    assert g.available and g.evidence["coverage"]["status"] == "partial"
    assert g.evidence["confidence"] == "low" and "nearest ocean cell" in g.notes[0]
    assert g.evidence["location"]["lon"] == 72.8333                  # the ocean cell used, not the requested 72.95


def test_inland_point_is_unavailable_not_invented(data_dir):
    g = CopernicusMarineConnector().sample("waves", 18.5, 74.0, T)
    assert not g.available and g.values == {} and "No valid waves ocean cell" in g.notes[0]


def test_time_outside_data_range_is_reported(data_dir):
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.0, parse_ist(fixture_iso(14, 6)))
    assert not g.available and f"covers {fixture_iso(0, 5, 30)}" in g.notes[0]


def test_prefetched_cache_wins_and_is_not_a_fixture(data_dir):
    make_copernicus(data_dir / "processed" / "copernicus")
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.0, T)
    assert g.evidence["is_fixture"] is False and g.evidence["freshness"]["status"] == "fresh"


def test_live_mode_never_uses_fixtures(data_dir, monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "live")
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.0, T)
    assert not g.available and "refresh_data.py" in g.notes[0]


def test_fixtures_mode_ignores_cache(data_dir, monkeypatch):
    make_copernicus(data_dir / "processed" / "copernicus")
    monkeypatch.setattr(settings, "data_mode", "fixtures")
    assert CopernicusMarineConnector().sample("waves", 18.5, 72.0, T).evidence["is_fixture"] is True


def test_old_cache_is_marked_stale(data_dir):
    import os, time
    make_copernicus(data_dir / "processed" / "copernicus")
    old = time.time() - 48 * 3600
    for f in (data_dir / "processed" / "copernicus").glob("*.nc"):
        os.utime(f, (old, old))
    g = CopernicusMarineConnector().sample("waves", 18.5, 72.0, T)
    assert g.evidence["freshness"]["status"] == "stale" and g.evidence["confidence"] == "low"


def test_open_meteo_values_and_visibility_in_km(data_dir):
    s = OpenMeteoConnector().sample(18.5, 72.0, T)
    assert s.available and s.values == {"wind_speed_ms": 5.0, "wind_gust_ms": 7.0, "wind_direction_deg": 270.0,
                                        "rain_rate_mm_h": 0.2, "visibility_km": 9.38}
    ev = s.evidence
    assert ev["source"]["source_id"] == "open_meteo" and "CC BY 4.0" in ev["source"]["license"]
    assert ev["valid_at"] == fixture_when_ist() and ev["fetched_at"] == fixture_iso(-1, 11, 30)


def test_open_meteo_outside_area_and_time(data_dir):
    assert not OpenMeteoConnector().sample(10.0, 72.0, T).available
    s = OpenMeteoConnector().sample(18.5, 72.0, parse_ist(fixture_iso(14, 6)))
    assert not s.available and "covers" in s.notes[0]


def test_coarse_dataset_may_snap_farther_than_fine_ones(data_dir):
    """Chlorophyll (28 km cells) may snap up to 42 km; waves (9 km cells) only 15 km."""
    chl = CopernicusMarineConnector().sample("chlorophyll", 18.5, 73.0, T)
    assert chl.available and chl.evidence["coverage"]["status"] == "partial" and chl.evidence["confidence"] == "low"
    assert "26" in chl.notes[0] or "25" in chl.notes[0]
    waves = CopernicusMarineConnector().sample("waves", 18.5, 73.0, T)
    assert not waves.available and "within 15 km" in waves.notes[0]
