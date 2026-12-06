"""Functions that are not built yet. They return a valid contract envelope with status 'error',
so B's code and the number guard behave honestly instead of crashing."""
from app.tools.common import envelope

_NOT_YET = "Not implemented yet."
_ZERO_COST = {"distance": 0.0, "wave_penalty": 0.0, "current_penalty": 0.0, "hazard_penalty": 0.0, "total": 0.0}


def compute_risk(**kw) -> dict:
    return envelope("compute_risk", "error", kw, [], _NOT_YET, risk_level=None, risk_score=None, factors=[],
                    official_warning_override={"applied": False, "warning_id": None,
                                               "model_level_before_override": None},
                    model_label="Proposed risk model - requires validation")


def compute_pfz(**kw) -> dict:
    return envelope("compute_pfz", "error", kw, [], _NOT_YET,
                    cells={"type": "FeatureCollection", "features": []}, confidence="low",
                    disclaimer="Habitat suitability indication, not a guarantee of fish presence.")


def check_geofence(**kw) -> dict:
    return envelope("check_geofence", "error", kw, [], _NOT_YET, inside_restricted=None, zones=[],
                    violating_segments=[])


def check_route_geofence(**kw) -> dict:
    return envelope("check_route_geofence", "error", kw, [], _NOT_YET, inside_restricted=None, zones=[],
                    violating_segments=[])


def compute_route(**kw) -> dict:
    return envelope("compute_route", "error", kw, [], _NOT_YET, path=None, distance_km=None, distance_nm=None,
                    cost_breakdown=dict(_ZERO_COST), hazards_avoided=[],
                    disclaimer="Computed route is not a guaranteed safe route.")


def run_quality_gate(**kw) -> dict:
    return envelope("run_quality_gate", "error", kw, [], _NOT_YET, overall="fail", checks=[], conflicts=[])
