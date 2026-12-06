import asyncio
import logging
from datetime import datetime

from app.config import settings
from app.llm.tool_registry import call_tool
from app.schemas import FinalResponse, QueryRequest
from app.supervisor.intent_parser import parse_intent
from app.supervisor.narrator import narrate
from app.supervisor.response_assembler import assemble, insufficient

log = logging.getLogger("orca.orchestrator")

TOOL_TIMEOUT_S = 8


async def _run(name: str, **kwargs) -> dict:
    """Runs one tool with a timeout. Errors are returned as data, never raised."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(call_tool, name, **kwargs), TOOL_TIMEOUT_S
        )
    except Exception as e:      # timeout, tool error, or A's module not importable yet
        log.warning("tool %s failed: %s", name, e)
        return {"error": f"{name} failed: {type(e).__name__}"}


def _demo_now() -> datetime | None:
    """The pretend 'now' for the demo (settings.demo_now_ist), or None to use the real clock."""
    return datetime.fromisoformat(settings.demo_now_ist) if settings.demo_now_ist else None


async def handle_query(req: QueryRequest) -> FinalResponse:
    # 1. Understand the question.
    intent = parse_intent(req.query, now=_demo_now())
    if intent.missing or intent.kind == "unknown":
        return insufficient(intent, req.language)

    # 2. Call A's tools in parallel (deterministic, no LLM involved).
    kw = dict(lat=intent.lat, lon=intent.lon, time=intent.time_ist)
    ocean, weather = await asyncio.gather(
        _run("get_ocean_conditions", **kw),
        _run("get_weather_hazards", **kw),
    )

    # 3. Build the grounded response: warnings first, evidence, caveats.
    resp = assemble(intent, ocean, weather, req.language)

    # 4. Let Groq rephrase the answer. Falls back to the template on any problem.
    resp.answer = await narrate(intent, ocean, weather, resp.answer, req.language)
    return resp