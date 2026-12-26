"""Provenance check for the evidence quality gate.

What it is
    Verifies that every evidence object carries the fields that make it
    traceable (evidence_id, source with a non-empty source_id and name, valid_at
    and fetched_at as IST +05:30 timestamps) and, when measurements are
    supplied, that every non-null measurement references evidence that exists
    in the list and has those provenance fields.

Why it exists
    T4 approved spec (26 Dec 2026): every non-null measurement must point to
    existing evidence containing source, valid_at and fetched_at; violations
    must fail and name the offending ids. The teampfl research also separates
    provenance from freshness so a stale-but-sourced value is distinguishable
    from an unsourced one.

Who calls it
    app.quality_gate.evaluate() through tools/quality.py -> run_quality_gate.
    Note on the contract: QualityCheck.check has no "provenance" enum value
    (contracts are law), so evaluate() reports a provenance failure through the
    "uncertainty" check's status/detail instead of emitting an invalid check.

What it must never do
    Treat a missing source or timestamp as valid, or raise on malformed input.
"""
from app.processing.normaliser import parse_ist

PROVENANCE_FIELDS = ("source", "valid_at", "fetched_at")


def _ev_id(ev: dict, index: int) -> str:
    val = ev.get("evidence_id") if isinstance(ev, dict) else None
    return val if isinstance(val, str) and val.strip() else f"<item {index + 1}>"


def _is_ist_time(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parse_ist(value)
        return True
    except (TypeError, ValueError):
        return False


def _missing_fields(ev: dict) -> list[str]:
    """Return the provenance fields absent or malformed on one evidence dict."""
    if not isinstance(ev, dict):
        return list(PROVENANCE_FIELDS)
    missing: list[str] = []
    src = ev.get("source")
    if not (isinstance(src, dict)
            and isinstance(src.get("source_id"), str) and src["source_id"].strip()
            and isinstance(src.get("name"), str) and src["name"].strip()):
        missing.append("source")
    if not _is_ist_time(ev.get("valid_at")):
        missing.append("valid_at")
    if not _is_ist_time(ev.get("fetched_at")):
        missing.append("fetched_at")
    return missing


def check_provenance(evidence_list: list[dict], measurements: list[dict] | None = None) -> dict:
    """Check provenance fields on evidence and (optionally) measurement links.

    Inputs:
        evidence_list: evidence dicts (already inside the quality-gate input).
        measurements: optional list of dicts shaped like tool measurements
            {"variable"/"name": str, "value": any, "evidence_ids": [str]}.
            Only non-null values are required to reference evidence (T4 spec).
    Output:
        {"status": "pass"|"fail", "detail": str, "evidence_ids": [offending or
        all examined ids]}. Not a contract QualityCheck because the schema enum
        has no "provenance" value; see module docstring.
    Failure behaviour: never raises; malformed items become violations.
    """
    violations: list[str] = []
    offending: list[str] = []
    seen: dict[str, int] = {}
    valid: dict[str, bool] = {}
    all_ids: list[str] = []

    for i, ev in enumerate(evidence_list or []):
        ev_id = _ev_id(ev, i)
        all_ids.append(ev_id)
        missing = _missing_fields(ev)
        valid[ev_id] = not missing
        if missing:
            violations.append(f"{ev_id} missing/invalid {', '.join(missing)}")
            offending.append(ev_id)
        if ev_id in seen:
            violations.append(f"{ev_id} duplicated (items {seen[ev_id] + 1} and {i + 1})")
            offending.append(ev_id)
        else:
            seen[ev_id] = i

    checked_meas = 0
    for i, m in enumerate(measurements or []):
        if not isinstance(m, dict):
            name = f"measurement[{i}]"
            violations.append(f"{name} is not an object")
            offending.append(name)
            continue
        if m.get("value") is None:            # a null value claims no measurement
            continue
        checked_meas += 1
        name = m.get("variable") or m.get("name") or f"measurement[{i}]"
        refs = m.get("evidence_ids")
        if not isinstance(refs, list) or not refs:
            violations.append(f"measurement {name} has a non-null value but no evidence_ids")
            offending.append(f"measurement:{name}")
            continue
        for ref in refs:
            if not isinstance(ref, str) or not ref.strip():
                violations.append(f"measurement {name} has an invalid evidence id {ref!r}")
                offending.append(f"measurement:{name}")
            elif ref not in seen:
                violations.append(f"measurement {name} references missing evidence {ref}")
                offending.append(ref)
            elif not valid.get(ref, False):
                violations.append(f"measurement {name} references {ref} which lacks provenance fields")
                offending.append(ref)

    if violations:
        uniq: list[str] = []
        for oid in offending:
            if oid not in uniq:
                uniq.append(oid)
        return {
            "status": "fail",
            "detail": "Provenance violation(s): " + "; ".join(violations)
                      + ". Offending ids: " + ", ".join(uniq) + ".",
            "evidence_ids": uniq,
        }
    return {
        "status": "pass",
        "detail": (f"Provenance OK: {len(all_ids)} evidence item(s) contain source, valid_at and fetched_at"
                   + (f"; {checked_meas} non-null measurement(s) reference existing evidence." if measurements is not None
                      else ".")),
        "evidence_ids": all_ids,
    }
