"""Developer A's public tool functions. B imports ONLY from here (via tool_registry).
Why a facade: connectors and engines can change freely behind these 7 names."""
from app.cache import cached_tool
from app.tools.ocean import get_ocean_conditions as _get_ocean_conditions
from app.tools.geofence import check_geofence, check_route_geofence
from app.tools.pfz import compute_pfz
from app.tools.risk import compute_risk
from app.tools.quality import run_quality_gate
from app.tools.stubs import compute_route
from app.tools.weather import get_weather_hazards as _get_weather_hazards

get_ocean_conditions = cached_tool("get_ocean_conditions")(_get_ocean_conditions)
get_weather_hazards = cached_tool("get_weather_hazards")(_get_weather_hazards)

__all__ = ["get_ocean_conditions", "get_weather_hazards", "compute_risk", "compute_pfz", "check_geofence",
           "check_route_geofence", "compute_route", "run_quality_gate"]
