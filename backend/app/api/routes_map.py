from fastapi import APIRouter
from app.api.state import get_last

router = APIRouter()


@router.get("/map/layers")
def map_layers():
    """Map layers (marker, PFZ, route, geofences) for the last answer."""
    resp = get_last()
    if resp is None or not resp.map_layers:
        return {"layers": []}
    return {"layers": resp.map_layers}


@router.get("/map/geofences")
def map_geofences():
    """Restricted zones / EEZ geofences (mock until A's geofence engine is wired)."""
    return {
        "geofences": [
            {"name": "Restricted zone (mock)", "type": "polygon", "coordinates": []},
            {"name": "EEZ (mock)", "type": "polygon", "coordinates": []},
        ]
    }
