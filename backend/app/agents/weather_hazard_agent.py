from app.agents.base_agent import BaseAgent


class WeatherHazardAgent(BaseAgent):
    name = "weather_hazard"
    prompt_file = "weather_hazard"
    allowed_tools = ["get_weather_hazards"]
