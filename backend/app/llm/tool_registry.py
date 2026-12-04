from datetime import datetime, timezone
from app.config import settings

# ---------- MOCKS (delete once A's tools are wired) ----------
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _mock_ocean(lat: float, lon: float, time: str) -> dict:
    return {
        "values": {"wave_height_m": 1.2, "swell_period_s": 8.0, "current_speed_ms": 0.4,
                   "sst_c": 28.6, "chlorophyll_mg_m3": 0.8},
        "evidence": [{"source": "MOCK-INCOIS Ocean State Forecast", "timestamp": _now(),
                      "freshness": "fixture", "coverage": "0.25 deg grid", "confidence": 0.7}],
    }

def _mock_weather(lat: float, lon: float, time: str) -> dict:
    return {
        "values": {"wind_speed_kmh": 18.0, "rain_mm_h": 0.0, "visibility_km": 8.0},
        "warnings": [],
        "evidence": [{"source": "MOCK-IMD", "timestamp": _now(),
                      "freshness": "fixture", "coverage": "district", "confidence": 0.7}],
    }

_MOCKS = {"get_ocean_conditions": _mock_ocean, "get_weather_hazards": _mock_weather}

# ---------- Schemas (mirror A's interface table) ----------
_LAT = {"type": "number", "description": "Latitude in decimal degrees"}
_LON = {"type": "number", "description": "Longitude in decimal degrees"}
_TIME = {"type": "string", "description": "ISO-8601 time in UTC"}
_POINT = {"type": "object", "properties": {"lat": _LAT, "lon": _LON}, "required": ["lat", "lon"]}

def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}

TOOL_SCHEMAS: dict[str, dict] = {t["function"]["name"]: t for t in [
    _tool("get_ocean_conditions",
          "Waves, swell, currents, sea surface temperature and chlorophyll at a point and time.",
          {"lat": _LAT, "lon": _LON, "time": _TIME}, ["lat", "lon", "time"]),
    _tool("get_weather_hazards",
          "Wind, rain, visibility and active IMD/INCOIS warnings at a point and time.",
          {"lat": _LAT, "lon": _LON, "time": _TIME}, ["lat", "lon", "time"]),
    _tool("compute_risk",
          "Operational risk level and score at a point and time. Official warnings override.",
          {"lat": _LAT, "lon": _LON, "time": _TIME}, ["lat", "lon", "time"]),
    _tool("compute_pfz",
          "Potential Fishing Zone suitability (not a guarantee of fish presence) for a bounding box.",
          {"bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
                    "description": "[min_lon, min_lat, max_lon, max_lat]"},
           "time": _TIME}, ["bbox", "time"]),
    _tool("check_geofence",
          "Whether a point lies in a restricted zone, and which one.",
          {"lat": _LAT, "lon": _LON}, ["lat", "lon"]),
    _tool("compute_route",
          "A* route between two points avoiding hazards and restricted zones. Not guaranteed safe.",
          {"start": _POINT, "end": _POINT, "time": _TIME}, ["start", "end", "time"]),
    _tool("run_quality_gate",
          "Freshness, coverage and conflict checks over a list of evidence objects.",
          {"evidence_list": {"type": "array", "items": {"type": "object"}}}, ["evidence_list"]),
]}


def schemas_for(names: list[str]) -> list[dict]:
    return [TOOL_SCHEMAS[n] for n in names]


def _resolve(name: str):
    if settings.use_mocks and name in _MOCKS:
        return _MOCKS[name]
    # A's real functions. Adjust this import to wherever A exposes them.
    from app import engines_api            # noqa: A to provide
    return getattr(engines_api, name)


def call_tool(name: str, **kwargs) -> dict:
    if name not in TOOL_SCHEMAS:
        raise ValueError(f"unknown tool: {name}")
    return _resolve(name)(**kwargs)