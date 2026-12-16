import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from app.schemas import Intent
from app.i18n.translate import normalize_digits

IST = ZoneInfo("Asia/Kolkata")

# Small gazetteer for the demo. Extend as scenarios require.
PLACES = {
    "mumbai": (18.94, 72.83), "goa": (15.30, 73.90), "kochi": (9.97, 76.24),
    "chennai": (13.08, 80.29), "visakhapatnam": (17.69, 83.22), "mangalore": (12.87, 74.84),
    "ratnagiri": (16.99, 73.30), "porbandar": (21.64, 69.60),
}

# Devanagari place names used by Hindi and Marathi speakers (plus English aliases).
PLACE_ALIASES = {
    "mumbai": ["mumbai", "मुंबई"],
    "goa": ["goa", "गोवा"],
    "kochi": ["kochi", "cochin", "कोची", "कोच्चि", "कोकी"],
    "chennai": ["chennai", "चेन्नई"],
    "visakhapatnam": ["visakhapatnam", "विशाखापत्तनम", "विशाखापट्टणम"],
    "mangalore": ["mangalore", "मंगलुरु", "मंगळूर"],
    "ratnagiri": ["ratnagiri", "रत्नागिरी"],
    "porbandar": ["porbandar", "पोरबंदर"],
}

KEYWORDS = [
    ("route",      re.compile(r"\b(routes?|paths?|navigate|sail from|go from)\b|मार्ग|रस्ता|रूट|मार्गे", re.I)),
    ("pfz",        re.compile(r"\b(pfz|fish|fishing zone|catch)\b|मछली|मासे|मच्छी|मासेमारी|मच्छीमारी|फिशिंग|पीएफझेड", re.I)),
    ("risk",       re.compile(r"\b(risks?|safe|safety|dangerous|warnings?|go out)\b|जोखिम|जोखीम|खतरा|धोका|सुरक्षित|सुरक्षा", re.I)),
    ("conditions", re.compile(r"\b(conditions?|waves?|swells?|currents?|sst|temperatures?|weather|sea|marine)\b|"
                              r"स्थितियाँ|स्थिति|स्थिती|परिस्थिती|समुद्री|लहरें|लहरी|लाटा|मौसम|हवामान|तापमान|प्रवाह|धारा", re.I)),
]


def _find_places(text: str) -> list[str]:
    """Canonical place keys in the order they appear in the query."""
    lowered = text.lower()
    hits: list[tuple[int, str]] = []
    for canonical, aliases in PLACE_ALIASES.items():
        positions: list[int] = []
        for alias in aliases:
            if alias.isascii():
                for m in re.finditer(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", lowered):
                    positions.append(m.start())
            else:
                start = lowered.find(alias)
                while start != -1:
                    positions.append(start)
                    start = lowered.find(alias, start + 1)
        if positions:
            hits.append((min(positions), canonical))
    hits.sort()
    return [canonical for _, canonical in hits]


def _parse_time(text: str, now_ist: datetime) -> datetime | None:
    t = normalize_digits(text).lower()
    day = now_ist
    tomorrow = any(w in t for w in ("tomorrow", "कल", "उद्या", "अगली सुबह", "अगले दिन"))
    today = any(w in t for w in ("today", "now", "आज", "अभी", "अत्ता", "आता"))
    if tomorrow:
        day = now_ist + timedelta(days=1)
    elif today:
        day = now_ist

    # English clock: "6 AM", "6:30 pm"
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        h = h % 12 + (12 if ap == "pm" else 0)
        return day.replace(hour=h, minute=mi, second=0, microsecond=0)

    # Hindi / Marathi clock: "सुबह 6 बजे", "सकाळी 6 वाजता"
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(?:बजे|वाजता|वाजते)", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if any(w in t for w in ("सुबह", "सकाळ", "morning")):
            h = h % 12
        elif any(w in t for w in ("दोपहर", "दुपार", "दुपारी", "afternoon")):
            if h < 12:
                h += 12
        elif any(w in t for w in ("शाम", "संध्याकाळ", "सायं", "evening")):
            if h < 12:
                h += 12
        elif any(w in t for w in ("रात", "रात्री", "night")):
            if h == 12:
                h = 0
            elif h < 12:
                h += 12
        return day.replace(hour=h % 24, minute=mi, second=0, microsecond=0)

    if tomorrow or today:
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
    t = normalize_digits(text).lower()

    kind = "unknown"
    for k, pattern in KEYWORDS:
        if pattern.search(t):
            kind = k
            break

    places = _find_places(t)
    loc = places[0] if places else None
    dest = places[1] if len(places) > 1 else None
    when = _parse_time(t, now_ist)

    # Without a place we do not pretend to know what the user meant.
    if loc is None:
        kind = "unknown"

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
        origin_name=loc.title() if (kind == "route" and loc) else None,
        origin_lat=PLACES[loc][0] if (kind == "route" and loc) else None,
        origin_lon=PLACES[loc][1] if (kind == "route" and loc) else None,
        destination_name=dest.title() if (kind == "route" and dest) else None,
        destination_lat=PLACES[dest][0] if (kind == "route" and dest) else None,
        destination_lon=PLACES[dest][1] if (kind == "route" and dest) else None,
    )


def to_ist_display(time_ist: str | None) -> str | None:
    if not time_ist:
        return None
    return datetime.fromisoformat(time_ist).astimezone(IST).strftime("%d %b %Y, %H:%M IST")
