from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def classify_freshness(fetched_at: datetime, is_fixture: bool, now: datetime | None,
                       fresh_hours: float, stale_hours: float, ignore_age: bool = False) -> tuple[str, int | None]:
    """Returns (status, age_minutes).
    Fixtures are frozen on purpose, so their age says nothing: status 'unknown'."""
    if is_fixture or ignore_age:          # frozen or static data: its age says nothing
        return "unknown", None
    now = now or datetime.now(IST)
    age_h = (now - fetched_at).total_seconds() / 3600
    age_min = max(0, int(age_h * 60))
    if age_h <= fresh_hours:
        return "fresh", age_min
    if age_h <= stale_hours:
        return "aging", age_min
    return "stale", age_min
