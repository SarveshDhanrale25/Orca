"""Developer A's public tool functions. B imports ONLY from here (via tool_registry).
Why a facade: connectors and engines can change freely behind these 7 names."""
from app.tools.ocean import get_ocean_conditions
from app.tools.stubs import (check_geofence, check_route_geofence, compute_pfz, compute_risk, compute_route,
                             run_quality_gate)
from app.tools.weather import get_weather_hazards

__all__ = ["get_ocean_conditions", "get_weather_hazards", "compute_risk", "compute_pfz", "check_geofence",
           "check_route_geofence", "compute_route", "run_quality_gate"]
