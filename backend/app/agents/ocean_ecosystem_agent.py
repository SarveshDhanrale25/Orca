from app.agents.base_agent import BaseAgent


class OceanEcosystemAgent(BaseAgent):
    name = "ocean_ecosystem"
    prompt_file = "ocean_ecosystem"
    allowed_tools = ["get_ocean_conditions"]
