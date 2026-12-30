"""Cross-source conflict detector for the quality gate.

What it is
    Compares numeric readings of the same variable and unit coming from
    DIFFERENT sources and reports disagreement instead of silently choosing one
    (teampfl research doc 3 section 22 "Enhanced Source Conflict Engine":
    report agreement / disagreement; ORCA never resolves automatically).

Why it exists
    T4 approved spec (26 Dec 2026): same variable + same unit across different
    sources with a difference above an official or user-approved tolerance is
    added to conflicts[] with resolution "flagged_not_resolved"; with only one
    source the check must say "nothing to compare", not "no conflict".

Tolerance policy
    No official or user-approved numeric tolerance exists for ORCA variables
    (asked 26 Dec 2026; the 0.3 C / 1.0 C values on the teampfl site are
    illustrative, not an approved rule). The documented `tolerance` parameter
    therefore defaults to None = disabled: no tolerance is invented and ANY
    non-zero difference between different sources is flagged. If a tolerance is
    approved later it is a non-negative RELATIVE difference:
        relative difference = |a - b| / max(|a|, |b|)   (0 when both are 0)
    and differences above it are flagged. Identical values agree (0 difference).

Who calls it
    app.quality_gate.evaluate() through tools/quality.py -> run_quality_gate
    (evidence-only path), and engine callers/tests through detect_conflicts().

Contract limit
    evidence.schema.json evidence objects carry variable names and sources but
    no measured value or unit. The evidence-only check can therefore only report
    variable/source overlap and must say "nothing numeric to compare"; the pure
    engine detect_conflicts() handles actual numeric readings once a contract
    change is approved to pass them in.

What it must never do
    Resolve a conflict, say "no conflict" when nothing was compared, or compare
    readings from the same source as a cross-source conflict.
"""
import math

# Variables that are category flags, not numbers, so evidence overlap between
# sources cannot be a numeric conflict (e.g. SACHET and the curated IMD
# bulletin both list "active_warnings").
NON_NUMERIC_VARIABLES = frozenset({"active_warnings", "restricted_zones"})


def _rel_diff(a: float, b: float) -> float:
    """Relative difference |a-b| / max(|a|, |b|); 0 when both are 0."""
    scale = max(abs(a), abs(b))
    return 0.0 if scale == 0 else abs(a - b) / scale


def _check_tolerance(tolerance) -> float | None:
    if tolerance is None:
        return None
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) \
            or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be None (disabled) or a finite number >= 0")
    return float(tolerance)


def _validate_readings(readings) -> list[dict]:
    """Strict reading shape so a bad engine call fails loudly, never silently."""
    if not isinstance(readings, list):
        raise ValueError("readings must be a list of reading objects")
    out = []
    for i, r in enumerate(readings):
        if not isinstance(r, dict):
            raise ValueError(f"reading[{i}] is not an object")
        for key in ("variable", "unit", "source_id"):
            if not isinstance(r.get(key), str) or not r[key].strip():
                raise ValueError(f"reading[{i}].{key} must be a non-empty string")
        val = r.get("value")
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            raise ValueError(f"reading[{i}].value must be a finite number")
        out.append({
            "variable": r["variable"], "unit": r["unit"], "source_id": r["source_id"],
            "value": float(val),
            "evidence_id": r.get("evidence_id") if isinstance(r.get("evidence_id"), str) else None,
            "valid_at": r.get("valid_at") if isinstance(r.get("valid_at"), str) else None,
            "data_kind": r.get("data_kind") if isinstance(r.get("data_kind"), str) else None,
            "resolution_km": r.get("resolution_km")
            if isinstance(r.get("resolution_km"), (int, float)) and not isinstance(r.get("resolution_km"), bool)
            else None,
        })
    return out


def _tolerance_note(tolerance: float | None) -> str:
    if tolerance is None:
        return ("Tolerance disabled (no official/user-approved tolerance exists), "
                "so any non-zero difference between different sources is flagged.")
    return f"Approved relative-difference tolerance = {tolerance}."


def detect_conflicts(readings: list[dict], tolerance: float | None = None) -> dict:
    """Compare numeric readings of the same variable + unit across sources.

    Inputs:
        readings: list of {"variable": str, "value": finite number, "unit": str,
            "source_id": str, optional "evidence_id", "valid_at", "data_kind",
            "resolution_km"}.
        tolerance: None (default, disabled) or approved non-negative relative
            tolerance (see module docstring).
    Output:
        {"conflicts": [contract conflict dicts], "status": "pass"|"warn",
         "detail": str, "evidence_ids": [involved ids]}.
        status is "warn" when anything is flagged (never resolved here).
    Failure behaviour: raises ValueError on malformed readings/tolerance; the
    tool never passes raw readings yet, so no caller can trigger this in chat.
    """
    tol = _check_tolerance(tolerance)
    rows = _validate_readings(readings)
    if not rows:
        return {"conflicts": [], "status": "pass", "evidence_ids": [],
                "detail": "Nothing to compare: no numeric readings were supplied. " + _tolerance_note(tol)}

    groups: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        groups.setdefault((r["variable"], r["unit"]), []).append(r)

    units_by_var: dict[str, set[str]] = {}
    for variable, unit in groups:
        units_by_var.setdefault(variable, set()).add(unit)
    multi_unit = sorted(v for v, us in units_by_var.items() if len(us) > 1)

    conflicts, conflict_notes, ids = [], [], []
    compared = agreed = skipped = 0
    for (variable, unit) in sorted(groups):
        group = sorted(groups[(variable, unit)],
                       key=lambda r: (r["source_id"], r["value"], r["evidence_id"] or ""))
        sources = sorted({r["source_id"] for r in group})
        if len(sources) < 2:
            skipped += 1
            continue
        compared += 1
        max_rel = 0.0
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                if group[i]["source_id"] != group[j]["source_id"]:
                    max_rel = max(max_rel, _rel_diff(group[i]["value"], group[j]["value"]))
        flagged = (max_rel > 0.0) if tol is None else (max_rel > tol)
        if not flagged:
            agreed += 1
            continue

        # One entry per distinct (source_id, value, unit), deterministic order.
        values, seen = [], set()
        for r in group:
            key = (r["source_id"], r["value"], r["unit"])
            if key not in seen:
                seen.add(key)
                values.append({"source_id": r["source_id"], "value": r["value"], "unit": r["unit"]})
        conflicts.append({"variable": variable, "values": values, "resolution": "flagged_not_resolved"})
        for r in group:
            if r["evidence_id"] and r["evidence_id"] not in ids:
                ids.append(r["evidence_id"])

        # Teampfl context: report whether time, kind or resolution differ; the
        # contract conflict entry has no room for this, so it goes in detail.
        context = []
        valid_ats = {r["valid_at"] for r in group if r["valid_at"]}
        if len(valid_ats) > 1:
            context.append("valid_at differs")
        kinds = sorted({r["data_kind"] for r in group if r["data_kind"]})
        if len(kinds) > 1:
            context.append("data_kind differs (" + ", ".join(kinds) + ")")
        resolutions = {r["resolution_km"] for r in group if r["resolution_km"] is not None}
        if len(resolutions) > 1:
            context.append("resolution differs")
        vals = ", ".join(f"{v['source_id']}={v['value']} {v['unit']}" for v in values)
        conflict_notes.append(f"{variable} ({unit}): {vals}"
                              + (f" [context: {'; '.join(context)}]" if context else ""))

    parts = []
    if conflicts:
        parts.append(f"Conflict(s) flagged, not resolved: {'; '.join(conflict_notes)}.")
    if compared and not conflicts:
        parts.append(f"Compared {compared} variable/unit group(s) across different sources: values agree"
                     + (" exactly." if tol is None else f" within relative tolerance {tol}."))
    if not compared:
        parts.append(f"Nothing to compare: all {skipped} reading group(s) come from a single source.")
    elif skipped:
        parts.append(f"Nothing to compare for {skipped} group(s) reported by a single source.")
    if multi_unit:
        parts.append("Not compared across different units: " + ", ".join(multi_unit) + ".")
    parts.append(_tolerance_note(tol))
    return {"conflicts": conflicts, "status": "warn" if conflicts else "pass",
            "detail": " ".join(parts), "evidence_ids": ids or _all_ids(rows)}


def _all_ids(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        if r["evidence_id"] and r["evidence_id"] not in out:
            out.append(r["evidence_id"])
    return out


def check_conflict(evidence_list: list[dict], tolerance: float | None = None) -> dict:
    """Evidence-only conflict check returning a contract QualityCheck.

    Evidence objects have no numeric values or units (see module docstring), so:
    - no variable is reported by more than one source -> pass, "Nothing to
      compare ..." (never "no conflict");
    - a numeric variable is listed by >= 2 sources -> warn, saying the sources
      overlap but cannot be compared numerically without readings/units.
    Inputs: validated evidence dicts. Output: QualityCheck dict. Never raises.
    """
    _check_tolerance(tolerance)
    ids_by_var: dict[str, list[str]] = {}
    sources_by_var: dict[str, set[str]] = {}
    all_ids: list[str] = []
    for ev in evidence_list:
        ev_id = str(ev.get("evidence_id", ""))
        if ev_id and ev_id not in all_ids:
            all_ids.append(ev_id)
        src = ev.get("source") if isinstance(ev.get("source"), dict) else {}
        source_id = src.get("source_id") if isinstance(src.get("source_id"), str) else "unknown"
        variables = ev.get("variables") if isinstance(ev.get("variables"), list) else []
        for var in variables:
            if not isinstance(var, str) or not var.strip() or var in NON_NUMERIC_VARIABLES:
                continue
            sources_by_var.setdefault(var, set()).add(source_id)
            ids_by_var.setdefault(var, [])
            if ev_id and ev_id not in ids_by_var[var]:
                ids_by_var[var].append(ev_id)

    overlaps = sorted(v for v, srcs in sources_by_var.items() if len(srcs) >= 2)
    if not overlaps:
        return {
            "check": "conflict", "status": "pass", "evidence_ids": all_ids,
            "detail": (f"Nothing to compare: none of the {len(sources_by_var)} numeric variable(s) "
                       "is reported by more than one source. " + _tolerance_note(tolerance)),
        }
    involved: list[str] = []
    for var in overlaps:
        for ev_id in ids_by_var.get(var, []):
            if ev_id not in involved:
                involved.append(ev_id)
    overlap_notes = ", ".join(f"{var} ({', '.join(sorted(sources_by_var[var]))})" for var in overlaps)
    return {
        "check": "conflict", "status": "warn", "evidence_ids": involved,
        "detail": (f"Nothing numeric to compare for {len(overlaps)} variable(s) reported by several "
                   f"sources: {overlap_notes}; evidence objects carry no measured values or units. "
                   + _tolerance_note(tolerance)),
    }
