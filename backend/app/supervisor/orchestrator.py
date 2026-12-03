import asyncio
from app.schemas import QueryRequest, FinalResponse
from app.supervisor.intent_parser import parse_intent
from app.supervisor.response_assembler import assemble, insufficient
from app.llm.tool_registry import call_tool

TOOL_TIMEOUT_S = 8

async def _run(name: str, **kw):
    try:
        return await asyncio.wait_for(asyncio.to_thread(call_tool, name, **kw), TOOL_TIMEOUT_S)
    except Exception as e:           # timeout or tool error -> report, never guess
        return {"error": f"{name} failed: {type(e).__name__}"}

async def handle_query(req: QueryRequest) -> FinalResponse:
    intent = parse_intent(req.query)
    if intent.missing or intent.kind == "unknown":
        return insufficient(intent, req.language)

    kw = dict(lat=intent.lat, lon=intent.lon, time=intent.time_utc)
    ocean, weather = await asyncio.gather(
        _run("get_ocean_conditions", **kw), _run("get_weather_hazards", **kw))
    return assemble(intent, ocean, weather, req.language)