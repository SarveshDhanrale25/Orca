from fastapi import APIRouter
from app.api.state import get_last

router = APIRouter()


@router.get("/health")
def health():
    """Health plus data-freshness status (from the last answer's evidence)."""
    resp = get_last()
    freshness: dict[str, str] = {}
    if resp is not None:
        for e in resp.evidence:
            freshness[e.source] = e.freshness
    return {
        "status": "ok",
        "has_answer": resp is not None,
        "data_freshness": freshness,
    }
