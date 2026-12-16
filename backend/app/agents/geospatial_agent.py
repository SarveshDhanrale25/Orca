from app.agents.base_agent import BaseAgent


class GeospatialAgent(BaseAgent):
    name = "geospatial"
    prompt_file = "geospatial"
    allowed_tools = ["check_geofence", "compute_route"]
