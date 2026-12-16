from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from app.schemas import QueryRequest, FinalResponse
from app.supervisor.orchestrator import handle_query
from app.api.state import set_last
from app.api.cache import get_cached, cache_query
from app.api.streaming import stream_query

router = APIRouter()


@router.post("/query", response_model=FinalResponse)
async def query(req: QueryRequest, stream: bool = False):
    # Streaming variant: POST /query?stream=true returns SSE events.
    if stream:
        return StreamingResponse(
            stream_query(req),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )
    # Cache repeated queries (same query and language).
    cached = get_cached(req.query, req.language)
    if cached is not None:
        return cached
    resp = await handle_query(req)
    set_last(resp)
    cache_query(req.query, req.language, resp)
    return resp
