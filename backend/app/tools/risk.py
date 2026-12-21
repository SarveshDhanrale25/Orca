"""The public `compute_risk` tool (what B's planner/tool registry calls).

What it is
    A thin, contract-safe wrapper around the pure risk engine: it calls the two
    existing facade tools (so cache, evidence, fixtures and warnings behave
    exactly as they do for a conditions answer), merges their evidence, loads the
    approved YAML rules and returns a RiskOutput envelope.

Why it exists
    B must not know about YAML files, evidence deduplication or status ordering.
    Keeping that here means `compute_risk(lat, lon, time)` is the only interface
    and every failure becomes a valid envelope instead of an exception.

Who calls it
    backend/app/llm/tool_registry.py -> B's planner/orchestrator.

What it must never do
    - Raise to the caller (invalid input and internal failures become status="error").
    - Upgrade a partial/insufficient input to "ok" or invent a missing risk level.
    - Read the clock for the risk decision itself; only the envelope timestamp does.
"""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

from app.engines.risk_engine import compute as compute_engine
from app.tools.common import check_point, envelope

log = logging.getLogger("orca.tools.risk")

MODEL_LABEL = "Proposed risk model - requires validation"
_RULES_DIR = Path(__file__).resolve().parents[1] / "engines" / "rules"
_STATUS_RANK = {"ok": 0, "partial": 1, "insufficient_data": 2, "error": 3}


def load_rules() -> dict:
    """Load both approved rule files as one engine mapping.

    The engine gets the thresholds document plus a "warning_precedence" key.
    Loading on each call is intentional: a rule-file change must take effect
    without restarting the process, and the files are tiny.
    """
    thresholds = yaml.safe_load((_RULES_DIR / "risk_thresholds.yaml").read_text(encoding="utf-8"))
    precedence = yaml.safe_load((_RULES_DIR / "warning_precedence.yaml").read_text(encoding="utf-8"))
    if not isinstance(thresholds, dict) or not isinstance(precedence, dict):
        raise ValueError("risk rule files must contain YAML mappings")
    if thresholds.get("model_label") != MODEL_LABEL:
        # The contract fixes this string; failing here is safer than emitting an
        # invalid RiskOutput with a silently different label.
        raise ValueError("risk_thresholds.yaml model_label does not match the contract")
    rules = dict(thresholds)
    rules["warning_precedence"] = precedence
    return rules


def _worst_status(*statuses) -> str:
    """Worst input status: error > insufficient_data > partial > ok.

    The risk result must not upgrade a partial input (for example an unconfirmed
    warning feed) to "ok", even when all three scored factors happen to exist.
    """
    normalized = [s if s in _STATUS_RANK else "error" for s in statuses]
    return max(normalized, key=_STATUS_RANK.get)


def _dedupe_text(items) -> list[str]:
    """Keep first occurrence order, drop exact duplicate limitation strings."""
    out: list[str] = []
    for item in items or []:
        if isinstance(item, str) and item not in out:
            out.append(item)
    return out


def _merge_evidence(*lists) -> list[dict]:
    """Union evidence by evidence_id (first occurrence wins, order preserved)."""
    out: list[dict] = []
    seen: set[str] = set()
    for evidence_list in lists:
        for ev in evidence_list or []:
            if not isinstance(ev, dict):
                continue
            ev_id = ev.get("evidence_id")
            if ev_id in seen:
                continue
            if ev_id is not None:
                seen.add(ev_id)
            out.append(ev)
    return out


def _empty_risk_fields() -> dict:
    return {
        "risk_level": None,
        "risk_score": None,
        "factors": [],
        "official_warning_override": {
            "applied": False,
            "warning_id": None,
            "model_level_before_override": None,
        },
        "model_label": MODEL_LABEL,
    }


def _error_result(inputs: dict, reason: str, limitations: list[str] | None = None) -> dict:
    return envelope("compute_risk", "error", inputs, [], reason,
                    limitations=limitations or [], **_empty_risk_fields())


def _call_facade(name: str, fn, **kwargs) -> dict:
    """Call a facade tool; an unexpected exception becomes an error-shaped result.

    The facade itself promises not to raise, but a future connector bug must not
    crash the chat. Keeping the other tool's result lets the model use whatever
    is still honest.
    """
    try:
        result = fn(**kwargs)
        if not isinstance(result, dict):
            raise TypeError("tool returned a non-dict result")
        return result
    except Exception as exc:                      # never let a data problem crash the chat
        log.exception("compute_risk: %s failed", name)
        return {"status": "error", "reason": f"{name} failed ({type(exc).__name__}).",
                "limitations": [], "evidence": []}


def compute_risk(lat, lon, time) -> dict:
    """Return a RiskOutput for one point/time.

    Inputs:
        lat, lon: decimal degrees.
        time: ISO-8601 with the IST +05:30 offset (never Z / naive).

    Output:
        A dict validating against contracts/schemas/engine_io.schema.json#/$defs/RiskOutput.
        status is the worst of the two input tools; if no scored factor exists it is
        "insufficient_data" (never "ok" and never a guessed level).
    """
    inputs = {"lat": lat, "lon": lon, "time": time}
    lat, lon, _when, err = check_point(lat, lon, time)
    if err:
        return _error_result(inputs, f"Risk could not be computed: {err}")

    # Why import inside the function: app.tools imports this module, so a top-level
    # import would be circular. This is also the real facade (cache wrappers included).
    import app.tools as facade

    ocean = _call_facade("get_ocean_conditions", facade.get_ocean_conditions,
                         lat=lat, lon=lon, time=time)
    weather = _call_facade("get_weather_hazards", facade.get_weather_hazards,
                           lat=lat, lon=lon, time=time)

    conditions = ocean.get("conditions") if ocean.get("status") != "error" else {}
    hazards = weather.get("hazards") if weather.get("status") != "error" else {}
    warnings = weather.get("active_warnings") if weather.get("status") != "error" else []
    conditions = conditions if isinstance(conditions, dict) else {}
    hazards = hazards if isinstance(hazards, dict) else {}
    warnings = warnings if isinstance(warnings, list) else []

    try:
        result = compute_engine(conditions, hazards, warnings, load_rules())
    except Exception as exc:
        log.exception("compute_risk engine failed")
        return _error_result(inputs, f"Risk could not be computed ({type(exc).__name__}).")

    status = _worst_status(ocean.get("status"), weather.get("status"))
    factors = result["factors"]
    if not factors and status != "error":
        # No scored factor (wave/swell/wind) -> nothing usable, even if other
        # variables exist. Gate A A6: null level/score, status insufficient_data.
        status = "insufficient_data"

    evidence = _merge_evidence(ocean.get("evidence"), weather.get("evidence"))
    limitations = _dedupe_text(
        list(ocean.get("limitations") or []) +
        list(weather.get("limitations") or []) +
        list(result.get("limitations") or [])
    )

    if status == "error":
        failures = [f"{name}: {res.get('reason', 'failed')}"
                    for name, res in (("get_ocean_conditions", ocean), ("get_weather_hazards", weather))
                    if res.get("status") == "error"]
        reason = "Risk could not be fully computed because " + "; ".join(failures or ["an input tool failed."])
        if factors:
            reason += (f" A model result ({result['risk_level']}, score {result['risk_score']:g}) "
                       "uses only the factors that were available.")
    elif not factors:
        reason = ("Risk could not be computed: no scored factor (wave height, swell height, "
                  "wind speed) was available. Official warnings, if any, are reported separately.")
    else:
        names = ", ".join(f["factor"] for f in factors)
        reason = (f"Risk level {result['risk_level']} (score {result['risk_score']:g}) from "
                  f"{len(factors)} scored factor(s): {names}.")
        override = result["official_warning_override"]
        if override.get("applied"):
            reason += (f" Official warning {override.get('warning_id')} raised the level from "
                       f"{override.get('model_level_before_override')} to {result['risk_level']}.")
        if status == "partial":
            reason += " Some input data or warning confirmation is missing; see limitations."
        elif status == "insufficient_data":
            reason += " Some input data is missing; see limitations."

    return envelope(
        "compute_risk", status, inputs, evidence, reason, limitations=limitations,
        risk_level=result["risk_level"],
        risk_score=result["risk_score"],
        factors=factors,
        official_warning_override=result["official_warning_override"],
        model_label=MODEL_LABEL,
    )
