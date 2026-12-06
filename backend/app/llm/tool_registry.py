from datetime import datetime, timedelta, timezone
from app.config import settings

IST = timezone(timedelta(hours=5, minutes=30))


# ---------- MOCKS (delete once A's tools are wired) ----------
# Mocks MUST match contracts/schemas/engine_io.schema.json exactly.
# backend/tests/unit/supervisor/test_contract_and_assembler.py checks this.
def _now_ist() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _mock_evidence(ev_id: str, name: str, dataset: str, variables: list[str],
                   lat: float, lon: float, time: str) -> dict:
    return {
        "evidence_id": ev_id,
        "source": {"source_id": "fixture", "name": name, "dataset_id": dataset,
                   "url": None, "license": "demo mock data"},
        "data_kind": "forecast",
        "variables": variables,
        "location": {"lat": lat, "lon": lon},
        "issued_at": None,
        "valid_at": time,
        "fetched_at": _now_ist(),
        "spatial_resolution_km": 9.0,
        "freshness": {"status": "fresh", "age_minutes": 0},
        "coverage": {"status": "full", "fraction": 1.0, "note": None},
        "confidence": "medium",
        "is_fixture": True,
        "checksum_sha256": None,
        "warnings": [],
        "reason": "Mock data used while A's real tools are not wired.",
    }


def _m(value, unit: str, ev_id: str) -> dict:
    return {"value": value, "unit": unit, "evidence_ids": [ev_id]}


def _mock_ocean(lat: float, lon: float, time: str) -> dict:
    ev = "ev_mock_ocean_0001"
    return {
        "function": "get_ocean_conditions", "status": "ok", "computed_at": _now_ist(),
        "inputs_used": {"lat": lat, "lon": lon, "time": time},
        "evidence": [_mock_evidence(ev, "MOCK Copernicus Marine", "MOCK-WAVES-PHY-BGC",
                                    ["wave_height_m", "sea_surface_temperature_c"], lat, lon, time)],
        "reason": "Mock ocean conditions.",
        "limitations": ["Mock data - not real."],
        "conditions": {
            "wave_height_m": _m(1.2, "m", ev), "wave_period_s": _m(8.0, "s", ev),
            "wave_direction_deg": _m(225.0, "deg", ev), "swell_height_m": _m(0.9, "m", ev),
            "current_speed_ms": _m(0.4, "m/s", ev), "current_direction_deg": _m(90.0, "deg", ev),
            "sea_surface_temperature_c": _m(28.6, "degC", ev), "chlorophyll_mg_m3": _m(0.8, "mg/m3", ev),
        },
    }


def _mock_weather(lat: float, lon: float, time: str) -> dict:
    ev = "ev_mock_weather_0001"
    return {
        "function": "get_weather_hazards", "status": "ok", "computed_at": _now_ist(),
        "inputs_used": {"lat": lat, "lon": lon, "time": time},
        "evidence": [_mock_evidence(ev, "MOCK IMD", "MOCK-IMD",
                                    ["wind_speed_ms", "visibility_km"], lat, lon, time)],
        "reason": "Mock weather hazards.",
        "limitations": ["Mock data - not real."],
        "hazards": {
            "wind_speed_ms": _m(5.0, "m/s", ev), "wind_gust_ms": _m(7.0, "m/s", ev),
            "wind_direction_deg": _m(270.0, "deg", ev), "rain_rate_mm_h": _m(0.0, "mm/h", ev),
            "visibility_km": _m(8.0, "km", ev),
        },
        "active_warnings": [],
    }


_MOCKS = {"get_ocean_conditions": _mock_ocean, "get_weather_hazards": _mock_weather}

# ---------- Schemas (mirror A's interface table) ----------
_LAT = {"type": "number", "description": "Latitude in decimal degrees"}
_LON = {"type": "number", "description": "Longitude in decimal degrees"}
_TIME = {"type": "string", "description": "ISO-8601 time in Indian Standard Time, always ending in +05:30"}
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
    # A's real functions live in backend/app/tools/ (agreed facade).
    from app import tools                  # noqa: A provides this package
    return getattr(tools, name)


def call_tool(name: str, **kwargs) -> dict:
    if name not in TOOL_SCHEMAS:
        raise ValueError(f"unknown tool: {name}")
    return _resolve(name)(**kwargs)