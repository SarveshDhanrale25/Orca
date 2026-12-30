"""Pure ORCA risk engine (no I/O, no clock, no randomness).

What it is
    Maps marine conditions + weather hazards + active official warnings to the
    contract fields of a RiskOutput: risk_level, risk_score, factors,
    official_warning_override and limitations.

Why it exists
    Risk is safety-critical and must be reproducible from the user-approved
    official classes in engines/rules/risk_thresholds.yaml. Keeping this module
    pure lets tests prove determinism and lets the tool layer own caching,
    evidence merging and envelope timestamps.

Who calls it
    backend/app/tools/risk.py only. B (frontend/LLM) calls compute_risk, never
    this module directly.

What it must never do
    - Invent a threshold, score, level or warning.
    - Treat a missing factor as zero.
    - Use the current clock or randomness.
    - Mutate the caller's conditions, hazards, warnings or rules dictionaries.
    - Apply a warning when no scored factor exists (Gate A A6).
"""
from __future__ import annotations

import math

# Why 1e-6 kt: the IMD lower bounds are inclusive (17 kt is already a depression),
# but converting m/s -> kt in binary floating point can put the exact 17/28/34 kt
# boundary a few 1e-14 kt below the integer. This tolerance only absorbs that
# float/6-decimal notation; it is ~0.0005 m/s and no output value is rounded.
DEFAULT_WIND_TOLERANCE_KT = 0.000001

_DISPLAY_NAMES = {
    "wave_height_m": "Wave height",
    "swell_height_m": "Swell height",
    "wind_speed_ms": "Wind speed",
}


def level_for_score(score: float | None, rules: dict) -> str | None:
    """Return the ORCA level for a 0-100 score using rules['score_to_level'].

    The bands are lower-bound inclusive (0 low, 25 moderate, 50 high, 75 severe).
    None in -> None out, because a missing score must never become "low".
    """
    if score is None:
        return None
    bands = rules.get("score_to_level") or []
    if not bands:
        raise ValueError("risk rules have no score_to_level bands")
    level = None
    for band in sorted(bands, key=lambda b: b["min"]):
        if score >= band["min"]:
            level = band["level"]
    if level is None:
        raise ValueError(f"score {score!r} is outside the score_to_level bands")
    return level


def _level_rank(level: str, rules: dict) -> int:
    """Rank a level using the order of the configured score bands (low=0 ... severe=3)."""
    ordered = []
    for band in sorted(rules.get("score_to_level") or [], key=lambda b: b["min"]):
        if band["level"] not in ordered:
            ordered.append(band["level"])
    try:
        return ordered.index(level)
    except ValueError as exc:
        raise ValueError(f"unknown risk level {level!r}") from exc


def _number(value) -> bool:
    """True only for a real, finite, non-boolean number (0.0 is a valid value)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _fmt(value: float) -> str:
    """Plain text for a reason; this is display formatting only, not scoring."""
    return f"{float(value):.6g}"


def _band_for(value: float, bands: list[dict], bounds: str, tolerance: float) -> dict:
    """Pick the first band that contains value.

    upper_inclusive: max belongs to the lower band (WMO: 4.0 m is rough).
    lower_inclusive: min belongs to the higher band (IMD: 17 kt is a depression),
    so the first band's max is an exclusive upper bound; tolerance is applied
    only to the comparison, never to the stored value.
    """
    if bounds not in ("upper_inclusive", "lower_inclusive"):
        raise ValueError(f"unsupported band bounds: {bounds!r}")
    for band in bands:
        upper = band.get("max")
        if upper is None:
            return band
        if bounds == "upper_inclusive":
            if value <= upper:
                return band
        else:  # lower_inclusive
            if value < upper - tolerance:
                return band
    raise ValueError("risk bands do not cover the value and have no open-ended final band")


def _measurement_for(group: dict, source_var: str, expected_unit: str):
    """Return (measurement, value, None) or (None, None, limitation) without mutating input."""
    measurement = group.get(source_var)
    if not isinstance(measurement, dict) or measurement.get("value") is None:
        return None, None, f"{source_var} is not available and was not scored."
    value = measurement.get("value")
    if not _number(value):
        return None, None, f"{source_var} was not scored because its value is not a finite number."
    if float(value) < 0:
        # Negative wave height / wind speed is physically impossible; scoring it as
        # the lowest band would silently hide bad input. Treat it as unusable.
        return None, None, f"{source_var} was not scored because its value is negative."
    unit = measurement.get("unit")
    if unit != expected_unit:
        return None, None, (f"{source_var} was not scored because its unit {unit!r} "
                            f"is not the expected {expected_unit!r}.")
    evidence_ids = measurement.get("evidence_ids")
    if not isinstance(evidence_ids, list) or not evidence_ids:
        return None, None, f"{source_var} was not scored because it has no evidence id."
    # Copy the measurement so the engine cannot mutate the caller's dict, while
    # preserving the original value/unit/evidence ids required by the contract.
    return {"value": value, "unit": unit, "evidence_ids": list(evidence_ids)}, value, None


def _precedence_for(rules: dict) -> dict:
    """Validate and return the configured severity -> precedence mapping.

    Why fail closed: a missing or empty warning_precedence block would
    otherwise silently disable the official-warning override (F1a). Raising
    turns that misconfiguration into a tool status="error" instead of an
    understated risk level.
    """
    config = rules.get("warning_precedence")
    if not isinstance(config, dict) or not config:
        raise ValueError("risk rules have no warning_precedence configuration")
    precedence = config.get("precedence")
    if not isinstance(precedence, dict) or not precedence:
        raise ValueError("warning_precedence has no precedence rules")
    for severity, rule in precedence.items():
        if not isinstance(rule, dict):
            raise ValueError(f"warning precedence for {severity!r} is not a mapping")
        min_level = rule.get("min_level")
        if min_level is not None:
            _level_rank(min_level, rules)   # raises for unknown levels
            min_score = rule.get("min_score")
            if not _number(min_score) or not (0 <= float(min_score) <= 100):
                raise ValueError(f"warning precedence for {severity!r} has invalid min_score")
    return precedence


def _inspect_warnings(warnings, precedence: dict, rules: dict):
    """Return (best_qualifying_warning, limitations) without applying anything.

    Only warning/severe_warning force a level; a known watch/advisory severity
    is valid context and is not a limitation. A malformed entry or unknown
    severity is disclosed in limitations rather than silently dropped (F1a).
    The weather tool has already filtered warnings by activity and region; the
    engine has no clock. Ties are deterministic: latest valid_from first, then
    warning_id.
    """
    limitations: list[str] = []
    if warnings is None:
        warnings = []
    if not isinstance(warnings, list):
        return None, ["Warnings input was not a list and was not applied."]
    candidates = []
    for index, warning in enumerate(warnings, start=1):
        if not isinstance(warning, dict):
            limitations.append(f"Warning entry {index} is malformed and was not applied.")
            continue
        raw_severity = warning.get("severity")
        severity = raw_severity.lower() if isinstance(raw_severity, str) else ""
        rule = precedence.get(severity)
        if not isinstance(rule, dict):
            label = warning.get("warning_id") or f"entry {index}"
            limitations.append(
                f"Warning {label} has an unknown or missing severity {raw_severity!r} "
                "and was not applied."
            )
            continue
        if not rule.get("min_level"):
            continue   # watch/advisory: context only, no forced level (Gate A A5)
        rank = _level_rank(rule["min_level"], rules)
        key = (rank, str(warning.get("valid_from") or ""), str(warning.get("warning_id") or ""))
        candidates.append((key, warning, rule))
    best = max(candidates, key=lambda item: item[0]) if candidates else None
    return best, limitations


def compute(conditions: dict, hazards: dict, warnings: list, rules: dict) -> dict:
    """Compute risk fields from already-fetched inputs.

    Args:
        conditions: get_ocean_conditions()["conditions"] (measurements in canonical units).
        hazards: get_weather_hazards()["hazards"] (measurements in canonical units).
        warnings: get_weather_hazards()["active_warnings"] (already active + region-relevant).
        rules: risk_thresholds.yaml content plus a "warning_precedence" mapping loaded
            from warning_precedence.yaml.

    Returns:
        A dict with risk_level, risk_score, factors, official_warning_override and
        limitations. risk_level/risk_score are None when no scored factor is usable.
        The caller (tools/risk.py) builds the contract envelope and sets status.

    Raises:
        ValueError when the rules are missing/inconsistent (including missing or
        empty warning_precedence; F1a). Malformed or unknown-severity warnings do
        not raise; they are disclosed in limitations.
    """
    if not isinstance(conditions, dict) or not isinstance(hazards, dict):
        raise ValueError("conditions and hazards must be dictionaries")
    if not isinstance(rules, dict):
        raise ValueError("rules must be a dictionary")
    # Validate precedence even when no factor is scored: a missing/empty block
    # must never silently turn official warnings into a no-op (F1a).
    precedence = _precedence_for(rules)

    factors: list[dict] = []
    limitations: list[str] = []
    points_seen: list[float] = []
    factor_specs = rules.get("factors") or {}
    if not isinstance(factor_specs, dict) or not factor_specs:
        raise ValueError("risk rules have no factors")

    for yaml_key, spec in factor_specs.items():
        if not isinstance(spec, dict):
            raise ValueError(f"risk factor {yaml_key!r} is not a mapping")
        source_var = spec.get("source_variable", yaml_key)
        source_group = spec.get("source_group", "conditions")
        if source_group not in ("conditions", "hazards"):
            raise ValueError(f"{yaml_key}: unsupported source_group {source_group!r}")
        group = conditions if source_group == "conditions" else hazards
        expected_unit = spec.get("source_unit") or spec.get("unit")
        if not expected_unit:
            raise ValueError(f"{yaml_key}: missing unit")

        measurement, value, problem = _measurement_for(group, source_var, expected_unit)
        if problem:
            limitations.append(problem)
            continue

        band_value = float(value)
        if spec.get("convert_from") == "m/s":
            factor = float(spec.get("factor") or (3600.0 / 1852.0))
            if factor <= 0:
                raise ValueError(f"{yaml_key}: conversion factor must be positive")
            band_value *= factor
        bands = spec.get("bands") or []
        if not isinstance(bands, list) or not bands:
            raise ValueError(f"{yaml_key}: no bands")
        band = _band_for(band_value, bands, spec.get("bounds", "upper_inclusive"),
                         float(spec.get("boundary_tolerance", 0.0)))

        points = band.get("points")
        if not _number(points) or not (0 <= float(points) <= 100):
            raise ValueError(f"{yaml_key}: band points must be a number in 0..100")
        points = float(points)
        derived_level = level_for_score(points, rules)
        declared_level = band.get("level")
        if declared_level and declared_level != derived_level:
            # Fail closed: a YAML/doc inconsistency must never silently score.
            raise ValueError(f"{yaml_key}: band level {declared_level!r} does not match "
                             f"points {points} -> {derived_level!r}")

        label = spec.get("label") or _DISPLAY_NAMES.get(source_var, source_var.replace("_", " "))
        classification = band.get("classification") or "official class"
        band_text = band.get("text") or f"max {band.get('max')}"
        unit = measurement["unit"]
        if spec.get("convert_from") == "m/s":
            reason = (f"{label} {_fmt(value)} m/s ({_fmt(band_value)} kt) is in the "
                      f"{band_text} band ({classification}) = {derived_level}.")
        else:
            reason = (f"{label} {_fmt(value)} {unit} is in the {band_text} band "
                      f"({classification}) = {derived_level}.")
        factors.append({
            "factor": source_var,
            "measurement": measurement,
            "threshold_text": f"{band_text} → {derived_level} ({_fmt(points)} points)",
            "points": points,
            "reason": reason,
        })
        points_seen.append(points)

    # Unscored variables are always disclosed, whether present or missing, so a
    # reader never assumes wave period/gusts/visibility/rain/current were scored.
    for name in rules.get("unscored") or []:
        limitations.append(f"{name} is not scored: no official threshold adopted.")

    best, warning_limitations = _inspect_warnings(warnings, precedence, rules)
    limitations.extend(warning_limitations)

    if not factors:
        # Gate A A6: no usable scored factor -> null level/score. An active official
        # warning does not manufacture a model level; B still shows the warning.
        return {
            "risk_level": None,
            "risk_score": None,
            "factors": [],
            "official_warning_override": {
                "applied": False,
                "warning_id": None,
                "model_level_before_override": None,
            },
            "limitations": limitations,
        }

    risk_score = max(points_seen)
    risk_level = level_for_score(risk_score, rules)
    override = {
        "applied": False,
        "warning_id": None,
        "model_level_before_override": None,
    }

    if best is not None:
        _, warning, rule = best
        forced_level = rule["min_level"]
        forced_score = float(rule.get("min_score") or 0.0)
        if _level_rank(forced_level, rules) > _level_rank(risk_level, rules):
            override = {
                "applied": True,
                "warning_id": warning.get("warning_id"),
                "model_level_before_override": risk_level,
            }
            risk_level = forced_level
            risk_score = max(risk_score, forced_score)

    if not (0 <= risk_score <= 100):
        raise ValueError(f"risk score {risk_score!r} is outside 0..100")

    return {
        "risk_level": risk_level,
        "risk_score": risk_score,
        "factors": factors,
        "official_warning_override": override,
        "limitations": limitations,
    }
