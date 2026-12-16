"""Shared helpers for Developer A's tool functions (what B calls).
Every function returns the envelope defined in contracts/schemas/engine_io.schema.json and
NEVER raises: problems become status 'error' or 'insufficient_data' with a plain reason."""
import logging
from datetime import datetime

from app.processing.normaliser import IST, ist_iso, parse_ist

log = logging.getLogger("orca.tools")


def meas(value, unit: str, ev_ids: list[str]) -> dict:
    return {"value": value, "unit": unit, "evidence_ids": ev_ids if value is not None else []}


def envelope(function: str, status: str, inputs: dict, evidence: list, reason: str,
             limitations: list[str] | None = None, **extra) -> dict:
    return {"function": function, "status": status, "computed_at": ist_iso(datetime.now(IST)),
            "inputs_used": inputs, "evidence": evidence, "reason": reason,
            "limitations": limitations or [], **extra}


def check_point(lat, lon, time):
    """Returns (lat, lon, time_ist_datetime, None) or (None, None, None, error_text)."""
    try:
        lat, lon = float(lat), float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None, None, None, "lat/lon are outside valid ranges."
        return lat, lon, parse_ist(time), None
    except (TypeError, ValueError) as e:
        return None, None, None, f"Invalid input: {e}"
