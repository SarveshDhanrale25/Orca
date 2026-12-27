import asyncio
import logging
from datetime import datetime

from app.config import settings
from app.llm.tool_registry import call_tool
from app.schemas import FinalResponse, QueryRequest
from app.supervisor.intent_parser import parse_intent
from app.supervisor.narrator import narrate
from app.supervisor.planner import plan
from app.supervisor.response_assembler import assemble, insufficient

log = logging.getLogger("orca.orchestrator")

TOOL_TIMEOUT_S = 8
MAX_RETRIES = 1          # exactly one retry for a failed or timed-out tool
RETRY_BACKOFF_S = 0.5


def _tool_args(intent, name: str) -> dict:
    """Build tool kwargs from the intent.

    Missing values are passed as None; A's tool then reports the failure,
    which becomes a caveat (never a guess).
    """
    if name in ("get_ocean_conditions", "get_weather_hazards", "compute_risk"):
        return {"lat": intent.lat, "lon": intent.lon, "time": intent.time_ist}
    if name == "check_geofence":
        return {"lat": intent.lat, "lon": intent.lon}
    if name == "compute_route":
        start = {
            "lat": intent.origin_lat if intent.origin_lat is not None else intent.lat,
            "lon": intent.origin_lon if intent.origin_lon is not None else intent.lon,
        }
        end = {
            "lat": intent.destination_lat if intent.destination_lat is not None else intent.lat,
            "lon": intent.destination_lon if intent.destination_lon is not None else intent.lon,
        }
        return {"start": start, "end": end, "time": intent.time_ist}
    if name == "compute_pfz":
        # bbox is [min_lon, min_lat, max_lon, max_lat]; the intent gives one
        # point, so the bbox degenerates to that point. A's tool is the
        # source of truth for what it accepts.
        return {"bbox": [intent.lon, intent.lat, intent.lon, intent.lat],
                "time": intent.time_ist}
    return {}


async def _run(name: str, **kwargs) -> dict:
    """Runs one tool with a timeout. Errors are returned as data, never raised.

    One retry is allowed: a timeout or exception on the first attempt is
    retried once, then the failure is returned as {"error": ...}.
    """
    last: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(call_tool, name, **kwargs), TOOL_TIMEOUT_S
            )
        except Exception as e:      # timeout, tool error, or A's module not importable yet
            last = e
            log.warning("tool %s attempt %d failed: %s", name, attempt, e)
            if attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_BACKOFF_S * (2 ** attempt))
    return {"error": f"{name} failed: {type(last).__name__}"}


async def _run_tools(tool_names: list[str], intent) -> dict:
    """Run the planned tools in parallel; each has its own timeout and one retry."""
    coros = [(n, _run(n, **_tool_args(intent, n))) for n in tool_names]
    results = await asyncio.gather(*(c for _, c in coros))
    return {n: r for (n, _), r in zip(coros, results)}


def _add_caveat(caveats: list[str], text: str) -> None:
    """Append a caveat unless one already says the same thing."""
    if not any(text in c for c in caveats):
        caveats.append(text)


def _collect_evidence(by_name: dict) -> list[dict]:
    """Unique evidence objects from all tool results (same evidence_id = one)."""
    seen: set[str] = set()
    out: list[dict] = []
    for res in by_name.values():
        if not isinstance(res, dict) or not isinstance(res.get("evidence"), list):
            continue
        for ev in res["evidence"]:
            if not isinstance(ev, dict):
                continue
            ev_id = ev.get("evidence_id")
            if isinstance(ev_id, str):
                if ev_id in seen:
                    continue
                seen.add(ev_id)
            out.append(ev)
    return out


async def run_planned_tools(intent, tool_names: list[str]) -> dict:
    """Run the planned tools in parallel (per-tool timeout + one retry).

    Exposed so the streaming endpoint can reuse the exact same logic.
    """
    return await _run_tools(tool_names, intent)


def build_response(intent, lang: str, by_name: dict) -> FinalResponse:
    """Assemble the FinalResponse from the tool results in by_name."""
    ocean = by_name.get("get_ocean_conditions")
    weather = by_name.get("get_weather_hazards")
    resp = assemble(
        intent, ocean, weather, lang,
        risk=by_name.get("compute_risk"),
        pfz=by_name.get("compute_pfz"),
        route=by_name.get("compute_route"),
    )
    # Partial-failure handling: a tool that errored becomes a caveat;
    # the other tools' data still feeds the response.
    for name, res in by_name.items():
        if isinstance(res, dict) and "error" in res:
            _add_caveat(resp.caveats, f"{name} failed: {res['error']}")
    # T4 quality gate (Gate B): inspect unique evidence from all tool results;
    # warn/fail check details become caveats. Never crashes the response.
    try:
        gate = call_tool("run_quality_gate", evidence_list=_collect_evidence(by_name))
    except Exception as exc:
        gate = {"status": "error", "error": type(exc).__name__}
    if isinstance(gate, dict):
        if gate.get("status") == "error":
            _add_caveat(resp.caveats, f"quality gate failed: {gate.get('error', 'unknown error')}")
        else:
            for lim in gate.get("limitations", []):
                _add_caveat(resp.caveats, str(lim))
    return resp


def _demo_now() -> datetime | None:
    """The pretend 'now' for the demo (settings.demo_now_ist), or None to use the real clock."""
    return datetime.fromisoformat(settings.demo_now_ist) if settings.demo_now_ist else None


async def handle_query(req: QueryRequest) -> FinalResponse:
    # 1. Understand the question.
    intent = parse_intent(req.query, now=_demo_now())
    if intent.missing or intent.kind == "unknown":
        return insufficient(intent, req.language)

    # 2. Plan: which agents and tools are needed.
    plan_result = plan(intent)
    if not plan_result["ok"]:
        return insufficient(intent, req.language)

    # 3. Run the planned tools in parallel (per-tool timeout + one retry).
    by_name = await run_planned_tools(intent, plan_result["tools"])

    # 4. Build the grounded response: warnings first, evidence, caveats.
    resp = build_response(intent, req.language, by_name)

    # 5. Let Groq rephrase the answer. Falls back to the template on any problem.
    ocean = by_name.get("get_ocean_conditions")
    weather = by_name.get("get_weather_hazards")
    resp.answer = await narrate(intent, ocean, weather, resp.answer, req.language)
    return resp
