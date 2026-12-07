"""Unit, time and direction conversions. ONE place, so no connector converts on its own.
Contract rules: times are IST (+05:30); directions in degrees; canonical SI-style units."""
import math
from datetime import datetime, timedelta, timezone

import numpy as np

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc


def to_ist(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("naive datetime not allowed: attach a timezone first")
    return dt.astimezone(IST)


def ist_iso(dt: datetime) -> str:
    return to_ist(dt).isoformat(timespec="seconds")


def parse_ist(text: str) -> datetime:
    """Parses an ISO-8601 time that carries the +05:30 offset (what the contract requires)."""
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        raise ValueError("time must include the +05:30 offset")
    if dt.utcoffset() != timedelta(hours=5, minutes=30):
        raise ValueError("time must be in IST (+05:30)")
    return dt.astimezone(IST)


def utc_from_numpy(t64) -> datetime:
    """Copernicus NetCDF times are UTC datetime64 without a timezone."""
    secs = int(np.datetime64(t64, "s").astype("int64"))
    return datetime.fromtimestamp(secs, tz=UTC)


def utc_from_naive_iso(text: str) -> datetime:
    """Open-Meteo (timezone=GMT) returns times like '2026-12-05T00:00' meaning UTC."""
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def speed_dir_toward(u: float, v: float) -> tuple[float, float | None]:
    """u = eastward, v = northward (m/s). Returns (speed, direction the water flows TOWARD,
    degrees clockwise from north). Direction is None when the water is not moving."""
    speed = math.hypot(u, v)
    if speed < 1e-9:
        return 0.0, None
    return speed, (math.degrees(math.atan2(u, v)) + 360.0) % 360.0


def metres_to_km(m: float) -> float:
    return m / 1000.0


def clean(value, ndigits: int = 4):
    """NaN / None -> None, otherwise a plain rounded float (JSON-safe)."""
    if value is None:
        return None
    f = float(value)
    return None if math.isnan(f) else round(f, ndigits)
