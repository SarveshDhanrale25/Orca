from datetime import datetime, timezone
from app.config import settings

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

# ---- MOCKS: replace with contracts/sample_payloads once A commits them ----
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
        "warnings": [],   # e.g. [{"source":"IMD","text":"...","issued_at":"..."}]
        "evidence": [{"source": "MOCK-IMD", "timestamp": _now(),
                      "freshness": "fixture", "coverage": "district", "confidence": 0.7}],
    }

def _real(name):
    # A's functions; adjust the import path once A confirms where they live.
    from app import engines_api   # noqa  (A to provide)
    return getattr(engines_api, name)

TOOLS = {
    "get_ocean_conditions": _mock_ocean if settings.use_mocks else None,
    "get_weather_hazards":  _mock_weather if settings.use_mocks else None,
}

def call_tool(name: str, **kwargs) -> dict:
    fn = TOOLS.get(name) or _real(name)
    return fn(**kwargs)