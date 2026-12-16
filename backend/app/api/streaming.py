"""Streaming (SSE) variant of POST /query.

Emits events:
  {"type": "agent_start", "agent": <name>}
  {"type": "tool_start", "tool": <name>}
  {"type": "tool_done", "tool": <name>}
  {"type": "answer", "response": <FinalResponse>}
"""

import json

from app.api.state import set_last
from app.schemas import QueryRequest
from app.supervisor.intent_parser import parse_intent
from app.supervisor.narrator import narrate
from app.supervisor.orchestrator import build_response, run_planned_tools
from app.supervisor.planner import plan
from app.supervisor.response_assembler import insufficient


def _sse(obj) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


async def stream_query(req: QueryRequest):
    intent = parse_intent(req.query)
    if intent.missing or intent.kind == "unknown":
        resp = insufficient(intent, req.language)
        yield _sse({"type": "answer", "response": resp.model_dump()})
        return

    plan_result = plan(intent)
    if not plan_result["ok"]:
        resp = insufficient(intent, req.language)
        yield _sse({"type": "answer", "response": resp.model_dump()})
        return

    # Agent progress from the plan.
    for agent in plan_result["agents"]:
        yield _sse({"type": "agent_start", "agent": agent})

    # Tool progress from the plan, then run the planned tools.
    for tool in plan_result["tools"]:
        yield _sse({"type": "tool_start", "tool": tool})

    by_name = await run_planned_tools(intent, plan_result["tools"])

    for tool in plan_result["tools"]:
        yield _sse({"type": "tool_done", "tool": tool})

    # Build the grounded response (same code path as handle_query).
    resp = build_response(intent, req.language, by_name)
    ocean = by_name.get("get_ocean_conditions")
    weather = by_name.get("get_weather_hazards")
    resp.answer = await narrate(intent, ocean, weather, resp.answer, req.language)

    set_last(resp)
    yield _sse({"type": "answer", "response": resp.model_dump()})
