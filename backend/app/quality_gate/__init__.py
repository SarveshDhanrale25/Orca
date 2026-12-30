"""Quality gate engine: runs the four contract checks over a list of evidence.

What it is
    A pure, deterministic combiner: freshest-ness, coverage, cross-source
    conflict and uncertainty (with provenance integrity folded into uncertainty
    because contracts/schemas/engine_io.schema.json QualityCheck.check only
    allows freshness/coverage/conflict/uncertainty and contracts are law).

Why it exists
    B should get one answer to "how trustworthy is this evidence list?" with
    overall = worst check, without knowing each check's rules.

Who calls it
    backend/app/tools/quality.py -> run_quality_gate (the public tool);
    B's orchestrator calls that tool after the planned tools (Gate B).

What it must never do
    Read the clock or randomness, mutate its input, silently drop a check, or
    report pass for an empty evidence list.
"""
from app.quality_gate.conflict_detector import check_conflict, detect_conflicts
from app.quality_gate.coverage import check_coverage
from app.quality_gate.freshness import check_freshness
from app.quality_gate.provenance import check_provenance
from app.quality_gate.uncertainty import check_uncertainty

CHECK_ORDER = ("freshness", "coverage", "conflict", "uncertainty")
_RANK = {"pass": 0, "warn": 1, "fail": 2}


def _empty_checks() -> list[dict]:
    """Four explicit failing checks: an empty list is 'not confirmed', not a pass."""
    return [{"check": name, "status": "fail", "evidence_ids": [],
             "detail": f"No evidence supplied, so {name} could not be checked."}
            for name in CHECK_ORDER]


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def evaluate(evidence_list: list[dict], *, measurements: list[dict] | None = None,
             readings: list[dict] | None = None, tolerance: float | None = None) -> dict:
    """Run every quality check and return the contract's extra fields.

    Inputs:
        evidence_list: validated evidence dicts; not mutated.
        measurements: optional measurement dicts for provenance link checking
            (contract QualityGateInput does not carry them; engine-level use).
        readings: optional numeric readings for the conflict engine (same note).
        tolerance: approved relative conflict tolerance or None (disabled).
    Output:
        {"overall": "pass"|"warn"|"fail", "checks": [4 QualityCheck dicts in
        CHECK_ORDER], "conflicts": [contract conflict dicts]}.
    Provenance failures are reported through the "uncertainty" check (status
    fail, detail names the offending ids) because the contract enum has no
    "provenance" check value; overall becomes fail either way.
    Failure behaviour: pure; malformed readings/tolerance raise ValueError
    (tool validation prevents that path; inputs come pre-validated).
    """
    if not evidence_list:
        return {"overall": "fail", "checks": _empty_checks(), "conflicts": []}

    fresh = check_freshness(evidence_list)
    cov = check_coverage(evidence_list)
    if readings is None:
        conf = check_conflict(evidence_list, tolerance)
        conflicts: list[dict] = []
    else:
        result = detect_conflicts(readings, tolerance)
        conf = {"check": "conflict", "status": result["status"],
                "detail": result["detail"], "evidence_ids": result["evidence_ids"]}
        conflicts = result["conflicts"]
    unc = check_uncertainty(evidence_list)
    prov = check_provenance(evidence_list, measurements)
    if prov["status"] == "fail":
        # Fold provenance failure into uncertainty: provenance fields cannot be
        # confirmed, so trust in the evidence is failed (contract has no
        # provenance enum value). Detail keeps the offending ids visible.
        detail = f"Provenance check failed: {prov['detail']}"
        if unc["status"] != "pass":
            detail += " " + unc["detail"]
        unc = {"check": "uncertainty", "status": "fail", "detail": detail,
               "evidence_ids": _dedupe(prov["evidence_ids"] + unc["evidence_ids"])}

    checks = [fresh, cov, conf, unc]
    overall = max((c["status"] for c in checks), key=lambda s: _RANK[s])
    return {"overall": overall, "checks": checks, "conflicts": conflicts}
