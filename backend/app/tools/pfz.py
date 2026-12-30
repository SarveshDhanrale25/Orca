"""The public `compute_pfz` tool (Gate E Option A: an honest "not available" reply).

What it is
    A contract-safe wrapper that rejects invalid input with status "error" and,
    for every valid request, returns a PFZOutput envelope with status
    "insufficient_data": empty FeatureCollection, no invented score, and a plain
    reason pointing the user to INCOIS's official PFZ advisories.

Why it exists
    Gate E (approved by the user on 28 Dec 2026, Option A) accepted the research
    in docs/agent_reports/W3.md: no official INCOIS method maps ORCA's coarse
    model SST/chlorophyll grid to a 0..1 cell suitability score. Returning an
    invented index would break the official-data-only rule, so the honest
    answer is "not available" plus the official source.

Who calls it
    backend/app/llm/tool_registry.py -> B's planner/orchestrator. The registered
    argument names bbox and time must stay as in contracts/schemas/engine_io.schema.json.

What it must never do
    Raise to the caller, invent cells/scores/suitability classes, or let an empty
    layer be read as "no fish" / "safe".
"""
import math

from app.processing.normaliser import parse_ist
from app.tools.common import envelope

# Contract constants (contracts/schemas/engine_io.schema.json#/$defs/PFZOutput).
# The disclaimer wording is mandatory for every PFZ output.
PFZ_DISCLAIMER = "Habitat suitability indication, not a guarantee of fish presence."
# Low confidence is the honest label when no suitability assessment was produced.
# The contract enum requires one of low/medium/high; low is the only non-misleading
# choice because there is no cell-level evidence to rate.
PFZ_CONFIDENCE = "low"

# Official source cited in docs/agent_reports/W3.md (accessed 27 Dec 2026):
# INCOIS Potential Fishing Zone Advisory page, the official operational service
# that publishes the daily PFZ advisories for the Indian coast.
INCOIS_PFZ_URL = "https://incois.gov.in/MarineFisheries/PfzAdvisory"

# Plain-language reason required by the approved Gate E Option A decision:
# the user must see why no PFZ cells were produced and where the official
# advisory can be found. No numeric thresholds or scores are included.
PFZ_NOT_AVAILABLE_REASON = (
    "PFZ is not available: no official method applies to the available data. "
    f"Use the official INCOIS PFZ advisories at {INCOIS_PFZ_URL}."
)

# Limitations explain the decision and the safe reading of the empty layer.
# Each is tied to the Gate E research in docs/agent_reports/W3.md.
PFZ_LIMITATIONS = [
    "No PFZ suitability score or cell was produced: INCOIS publishes no official method "
    "for ORCA's coarse model SST/chlorophyll inputs (Gate E Option A, docs/agent_reports/W3.md).",
    "An empty PFZ result does NOT mean there are no fish or that the area is safe; consult "
    f"the official INCOIS PFZ advisories at {INCOIS_PFZ_URL}.",
    "INCOIS PFZ advisories are not issued during marine fishing bans or adverse sea states.",
]


def _empty_cells() -> dict:
    """Empty GeoJSON FeatureCollection: no invented cell, because no official method applies."""
    return {"type": "FeatureCollection", "features": []}


def _error(inputs: dict, reason: str) -> dict:
    """Return a contract-valid PFZOutput error envelope; never raise to the caller."""
    return envelope(
        "compute_pfz", "error", inputs, [], reason, [],
        cells=_empty_cells(), confidence=PFZ_CONFIDENCE, disclaimer=PFZ_DISCLAIMER,
    )


def _validate_bbox(bbox) -> str | None:
    """Validate [min_lon, min_lat, max_lon, max_lat] per the BBox contract.

    Returns an error sentence or None when usable. Booleans, non-finite values,
    out-of-range coordinates and reversed bounds are rejected so a malformed
    request is an explicit error rather than a misleading "insufficient_data".
    """
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return "Invalid input: bbox must be [min_lon, min_lat, max_lon, max_lat]."
    values: list[float] = []
    for value in bbox:
        # bool is a subclass of int in Python; reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "Invalid input: bbox values must be finite numbers."
        number = float(value)
        if not math.isfinite(number):
            return "Invalid input: bbox values must be finite numbers."
        values.append(number)
    min_lon, min_lat, max_lon, max_lat = values
    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0):
        return "Invalid input: bbox longitude is outside [-180, 180]."
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        return "Invalid input: bbox latitude is outside [-90, 90]."
    if min_lon > max_lon or min_lat > max_lat:
        return "Invalid input: bbox minimums must not exceed maximums."
    return None


def compute_pfz(bbox=None, time=None, **extra) -> dict:
    """Return the honest PFZ "not available" PFZOutput for any valid request.

    Inputs:
        bbox: [min_lon, min_lat, max_lon, max_lat] in decimal degrees.
        time: ISO-8601 with the IST +05:30 offset (never Z / naive).
        extra: unknown keyword arguments are rejected as invalid input.

    Output:
        A dict validating against contracts/schemas/engine_io.schema.json#/$defs/PFZOutput.
        Valid input -> status "insufficient_data" (Gate E Option A: no official
        method applies to ORCA's data, so no score/cells are invented).
        Invalid input -> status "error" with a plain reason. Never raises.
    """
    inputs = {"bbox": bbox, "time": time}
    if extra:
        inputs.update(extra)
        return _error(inputs, f"Invalid input: unknown field(s): {', '.join(sorted(extra))}.")

    problem = _validate_bbox(bbox)
    if problem:
        return _error(inputs, problem)

    if time is None:
        return _error(inputs, "Invalid input: time is required in IST (+05:30).")
    try:
        parse_ist(time)
    except (TypeError, ValueError) as exc:
        return _error(inputs, f"Invalid input: {exc}.")

    return envelope(
        "compute_pfz", "insufficient_data", inputs, [],
        PFZ_NOT_AVAILABLE_REASON, list(PFZ_LIMITATIONS),
        cells=_empty_cells(), confidence=PFZ_CONFIDENCE, disclaimer=PFZ_DISCLAIMER,
    )
