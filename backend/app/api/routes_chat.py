from fastapi import APIRouter
from app.schemas import QueryRequest, FinalResponse
from app.supervisor.orchestrator import handle_query

router = APIRouter()

@router.post("/query", response_model=FinalResponse)
async def query(req: QueryRequest):
    return await handle_query(req)