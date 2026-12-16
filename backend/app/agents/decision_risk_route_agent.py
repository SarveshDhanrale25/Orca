from app.agents.base_agent import BaseAgent


class DecisionRiskRouteAgent(BaseAgent):
    name = "decision_risk_route"
    prompt_file = "decision_risk_route"
    allowed_tools = ["compute_risk", "compute_pfz", "compute_route"]
