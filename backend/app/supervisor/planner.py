"""Deterministic planner.

Maps an Intent to the specialist agents and to the A tools that must be
called. No LLM is involved: this is a fixed table.

Agent names below are the module names under app/agents/ (snake_case, matching
the files). Tool names are the registered tool names from
app/llm/tool_registry.py.

Mapping (fixed, mirrors the five specialist agents):

  conditions -> Data Acquisition + Ocean & Ecosystem + Weather & Hazard
                 tools: get_ocean_conditions, get_weather_hazards
  risk       -> Decision/Risk/Route
                 tools: compute_risk
  pfz        -> Decision/Risk/Route
                 tools: compute_pfz
  route      -> Geospatial + Decision/Risk/Route
                 tools: check_geofence, compute_route
"""

from app.schemas import Intent

PLAN_BY_INTENT: dict[str, dict] = {
    "conditions": {
        "agents": ["data_acquisition", "ocean_ecosystem", "weather_hazard"],
        "tools": ["get_ocean_conditions", "get_weather_hazards"],
    },
    "risk": {
        "agents": ["decision_risk_route"],
        "tools": ["compute_risk"],
    },
    "pfz": {
        "agents": ["decision_risk_route"],
        "tools": ["compute_pfz"],
    },
    "route": {
        "agents": ["geospatial", "decision_risk_route"],
        "tools": ["check_geofence", "compute_route"],
    },
}


def plan(intent: Intent) -> dict:
    """Return the plan for an intent.

    The plan is a dict:
      {"intent": <kind>, "agents": [...], "tools": [...], "ok": bool}

    ok is False when the intent is unknown or when location/time are missing
    (those must be reported, never guessed).
    """
    if intent.missing or intent.kind not in PLAN_BY_INTENT:
        return {"intent": intent.kind, "agents": [], "tools": [], "ok": False}
    spec = PLAN_BY_INTENT[intent.kind]
    return {
        "intent": intent.kind,
        "agents": list(spec["agents"]),
        "tools": list(spec["tools"]),
        "ok": True,
    }


def plan_for_query(text: str) -> dict:
    """Convenience wrapper: parse the query (no LLM) and plan from the intent."""
    from app.supervisor.intent_parser import parse_intent
    return plan(parse_intent(text))
