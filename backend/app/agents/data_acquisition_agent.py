from app.agents.base_agent import BaseAgent


class DataAcquisitionAgent(BaseAgent):
    name = "data_acquisition"
    prompt_file = "data_acquisition"
    allowed_tools = ["get_ocean_conditions", "get_weather_hazards"]
