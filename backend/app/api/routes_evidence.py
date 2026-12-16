from fastapi import APIRouter
from app.api.state import get_last

router = APIRouter()


@router.get("/evidence")
def get_evidence():
    """Evidence for the most recent answer (mock until A's provenance layer is wired)."""
    resp = get_last()
    if resp is None:
        return {"evidence": [], "note": "No answer yet."}
    return {"evidence": resp.evidence}
