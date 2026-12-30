"""Single source of truth for the demo fixtures' clock (C4, approved 29 Dec 2026).

What it is
    Loads `evaluation/fixture_clock.yaml` and derives every scenario/test clock
    from its one `fixture_start_utc` setting, plus the refreshed SACHET snapshot
    expectations. Only tests and the scenario runner use this module; runtime
    tools still read the time from the request and `DEMO_NOW_IST` config.

Why it exists
    W5 found the 6 Dec fixture date hard-coded across the scenario runner,
    scenarios.yaml and several tests, so the 11 Jan 2027 refresh would need
    scattered clock edits. Editing one setting file now moves every clock.

Boundary helpers (all derived from `fixture_start_utc`, never a second date):
    - fixture_start_utc(): aware UTC start of the Copernicus/Open-Meteo grids.
    - fixture_start_naive_utc(): naive UTC start for synthetic xarray times.
    - fixture_ist(day, hour, minute, second): IST datetime on the fixture start's
      IST calendar date plus day_offset.
    - fixture_when_ist(): fixture start + 6 h (inside waves/physics/wind).
    - scenario_demo_now_ist(): fixture start date at 08:00 IST; scenario
      "tomorrow 6 AM" is then fixture start + 30.5 h (inside all three sources).
    - integration_demo_now_ist(): day before at 08:00 IST so "tomorrow 6 AM" is
      fixture start + 30 min (inside all three sources).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

IST = timezone(timedelta(hours=5, minutes=30))
_CLOCK_FILE = Path(__file__).resolve().parents[2] / "evaluation" / "fixture_clock.yaml"


def _load() -> dict:
    data = yaml.safe_load(_CLOCK_FILE.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or "fixture_start_utc" not in data:
        raise ValueError(f"{_CLOCK_FILE} must define fixture_start_utc")
    return data


def fixture_start_utc() -> datetime:
    raw = str(_load()["fixture_start_utc"]).strip()
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("fixture_start_utc must include a UTC offset or Z")
    return dt.astimezone(timezone.utc)


def fixture_start_naive_utc() -> datetime:
    """Naive UTC start used to build synthetic xarray/Open-Meteo times."""
    return fixture_start_utc().replace(tzinfo=None)


def fixture_ist(day_offset: int = 0, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    """IST datetime on the fixture start's IST calendar date plus day_offset."""
    base = fixture_start_utc().astimezone(IST)
    midnight = base.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + timedelta(days=day_offset, hours=hour, minutes=minute, seconds=second)


def fixture_iso(day_offset: int = 0, hour: int = 0, minute: int = 0, second: int = 0) -> str:
    return fixture_ist(day_offset, hour, minute, second).isoformat(timespec="seconds")


def fixture_when_ist() -> str:
    """Test clock: fixture start + 6 h (for a 00:00 UTC start this is 11:30 IST)."""
    return (fixture_start_utc() + timedelta(hours=6)).astimezone(IST).isoformat(timespec="seconds")


def scenario_demo_now_ist() -> str:
    """Scenario runner clock: fixture start date at 08:00 IST."""
    return fixture_iso(0, 8)


def integration_demo_now_ist() -> str:
    """Integration chat clock: day before the fixture start at 08:00 IST."""
    return fixture_iso(-1, 8)


def snapshot_fetched_at_ist() -> str:
    return str(_load()["snapshot_fetched_at_ist"])


def snapshot_alert_count() -> int:
    return int(_load()["snapshot_alert_count"])
