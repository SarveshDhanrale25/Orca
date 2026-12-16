import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from app.schemas import Intent

IST = ZoneInfo("Asia/Kolkata")

# Small gazetteer for the demo. Extend as scenarios require.
PLACES = {
    "mumbai": (18.94, 72.83), "goa": (15.30, 73.90), "kochi": (9.97, 76.24),
    "chennai": (13.08, 80.29), "visakhapatnam": (17.69, 83.22), "mangalore": (12.87, 74.84),
    "ratnagiri": (16.99, 73.30), "porbandar": (21.64, 69.60),
}

KEYWORDS = [
    ("route",      r"\b(routes?|paths?|navigate|sail from|go from)\b"),
    ("pfz",        r"\b(pfz|fish|fishing zone|catch)\b"),
    ("risk",       r"\b(risks?|safe|safety|dangerous|warnings?|go out)\b"),
    ("conditions", r"\b(conditions?|waves?|swells?|currents?|sst|temperatures?|weather|sea|marine)\b"),
]

def _parse_time(text: str, now_ist: datetime) -> datetime | None:
    t = text.lower()
    day = now_ist
    if "tomorrow" in t:
        day = now_ist + timedelta(days=1)
    elif "today" not in t and "now" not in t and not re.search(r"\d", t):
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        h = h % 12 + (12 if ap == "pm" else 0)
        return day.replace(hour=h, minute=mi, second=0, microsecond=0)
    if "tomorrow" in t or "today" in t:
        return day.replace(minute=0, second=0, microsecond=0)
    return None

def _default_now() -> datetime:
    """Reference "now": the DEMO_NOW_IST setting when set, else the real current time."""
    from app.config import settings
    v = (getattr(settings, "demo_now_ist", "") or "").strip()
    if v:
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            pass
    return datetime.now(timezone.utc)

def parse_intent(text: str, now: datetime | None = None) -> Intent:
    now_ist = (now or _default_now()).astimezone(IST)
    t = text.lower()

    kind = "unknown"
    for k, pattern in KEYWORDS:
        if re.search(pattern, t):
            kind = k
            break

    loc = next((p for p in PLACES if p in t), None)
    when = _parse_time(t, now_ist)

    missing = []
    if loc is None:
        missing.append("location")
    if when is None:
        missing.append("time")

    return Intent(
        kind=kind,
        location_name=loc.title() if loc else None,
        lat=PLACES[loc][0] if loc else None,
        lon=PLACES[loc][1] if loc else None,
        time_ist=when.isoformat(timespec="seconds") if when else None,
        missing=missing,
    )

def to_ist_display(time_ist: str | None) -> str | None:
    if not time_ist:
        return None
    return datetime.fromisoformat(time_ist).astimezone(IST).strftime("%d %b %Y, %H:%M IST")