"""Common helpers for all connectors: building evidence objects and the confidence rule.
Why: every connector must describe its data the same way (contracts/schemas/evidence.schema.json)."""
from datetime import datetime
from pathlib import Path

from app.catalog.source_registry import SOURCES
from app.config import settings
from app.processing.normaliser import IST, ist_iso
from app.quality_gate.freshness import classify_freshness


def file_fetched_at(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=IST)


def confidence_for(snapped: bool, freshness_status: str, time_offset_min: float, step_min: int) -> str:
    """'high' is never given: these are model forecasts, not validated observations.
    low  = snapped to another cell, stale data, or the time is more than a quarter step away
    medium = everything else."""
    if snapped or freshness_status == "stale" or abs(time_offset_min) > step_min / 4:
        return "low"
    return "medium"


def build_evidence(*, ev_id: str, source_id: str, dataset_id: str, url: str | None, data_kind: str,
                   variables: list[str], lat: float, lon: float, valid_at: datetime, fetched_at: datetime,
                   resolution_km: float | None, is_fixture: bool, snapped_km: float | None, snapped: bool,
                   time_offset_min: float, step_min: int, reason: str, checksum: str | None = None,
                   warnings: list[str] | None = None, now: datetime | None = None, static: bool = False,
                   fresh_hours: float | None = None, stale_hours: float | None = None,
                   confidence: str | None = None) -> dict:
    fresh, age = classify_freshness(fetched_at, is_fixture, now,
                                    fresh_hours or settings.cache_fresh_hours, stale_hours or settings.cache_stale_hours,
                                    ignore_age=static)
    confidence = confidence or confidence_for(snapped, fresh, time_offset_min, step_min)
    note = f"snapped to the nearest ocean cell {snapped_km:.1f} km away" if snapped else None
    return {
        "evidence_id": ev_id,
        "source": {"source_id": source_id, "name": SOURCES[source_id]["name"], "dataset_id": dataset_id,
                   "url": url, "license": SOURCES[source_id]["license"]},
        "data_kind": data_kind,
        "variables": variables,
        "location": {"lat": round(lat, 4), "lon": round(lon, 4)},
        "issued_at": None,                       # the files do not say which model run produced them
        "valid_at": ist_iso(valid_at),
        "fetched_at": ist_iso(fetched_at),
        "spatial_resolution_km": resolution_km,
        "freshness": {"status": fresh, "age_minutes": age},
        "coverage": {"status": "partial" if snapped else "full", "fraction": None, "note": note},
        "confidence": confidence,
        "is_fixture": is_fixture,
        "checksum_sha256": checksum,
        "warnings": warnings or [],
        "reason": reason,
    }
