"""C4: one checked-in fixture clock setting drives scenario and test clocks.

Why these matter: the 11 Jan 2027 fixture refresh must need only one date edit
(evaluation/fixture_clock.yaml), without scattered edits across tests/scenarios.
These tests prove the clock derives from that file, exposes consistent helpers,
and rejects a missing or malformed setting loudly rather than silently using a
stale date.
"""
from datetime import datetime, timedelta

import pytest
import yaml

from app import fixture_clock as fc


def test_clock_is_derived_from_the_single_manifest_setting():
    raw = yaml.safe_load(fc._CLOCK_FILE.read_text(encoding="utf-8"))
    assert isinstance(raw, dict) and raw["fixture_start_utc"]
    start = fc.fixture_start_utc()
    assert start.tzinfo is not None and start.utcoffset() == timedelta(0)
    assert fc.fixture_start_naive_utc() == start.replace(tzinfo=None)
    # 06:00 UTC on the fixture start day = 11:30 IST; scenario clock = 08:00 IST.
    assert fc.fixture_when_ist() == (start + timedelta(hours=6)).astimezone(fc.IST).isoformat(timespec="seconds")
    assert fc.fixture_iso(0, 11, 30) == fc.fixture_when_ist()
    assert fc.scenario_demo_now_ist() == fc.fixture_ist(0, 8).isoformat(timespec="seconds")
    assert fc.integration_demo_now_ist() == fc.fixture_ist(-1, 8).isoformat(timespec="seconds")
    assert isinstance(fc.snapshot_alert_count(), int) and fc.snapshot_alert_count() > 0
    assert datetime.fromisoformat(fc.snapshot_fetched_at_ist()).utcoffset() == timedelta(hours=5, minutes=30)


def test_missing_manifest_key_is_rejected(tmp_path, monkeypatch):
    bad = tmp_path / "fixture_clock.yaml"
    bad.write_text("snapshot_alert_count: 1\n", encoding="utf-8")
    monkeypatch.setattr(fc, "_CLOCK_FILE", bad)
    with pytest.raises(ValueError, match="fixture_start_utc"):
        fc.fixture_start_utc()


def test_naive_manifest_time_is_rejected(tmp_path, monkeypatch):
    bad = tmp_path / "fixture_clock.yaml"
    bad.write_text(yaml.safe_dump({"fixture_start_utc": "2026-12-06T00:00:00",
                                   "snapshot_fetched_at_ist": "2026-12-14T13:24:09+05:30",
                                   "snapshot_alert_count": 1}), encoding="utf-8")
    monkeypatch.setattr(fc, "_CLOCK_FILE", bad)
    with pytest.raises(ValueError, match="offset"):
        fc.fixture_start_utc()


def test_missing_manifest_file_fails_loudly(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "_CLOCK_FILE", tmp_path / "absent.yaml")
    with pytest.raises(FileNotFoundError):
        fc.fixture_start_utc()
