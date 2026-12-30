"""The public `run_quality_gate` tool (what B's planner/tool registry calls).

What it is
    A contract-safe wrapper around the pure quality-gate engine: validates the
    evidence_list input, runs freshness/coverage/conflict/uncertainty checks
    (provenance folded into uncertainty, see app.quality_gate) and returns a
    QualityGateOutput envelope.

Why it exists
    B must get one deterministic trust summary for the evidence returned by the
    other tools, without importing quality_gate internals or risking a crash
    from malformed input.

Who calls it
    backend/app/llm/tool_registry.py -> B's orchestrator (Gate B wiring) and
    directly in tests.

What it must never do
    Raise to the caller, mutate the input evidence, read the clock for the
    checks, or report pass for an empty/invalid evidence list.
"""
import logging

from app.quality_gate import evaluate
from app.tools.common import envelope

log = logging.getLogger("orca.tools.quality")

# Mirrors evidence.schema.json properties (additionalProperties: false). Kept
# explicit so an unknown field in an evidence item is an input error instead of
# being silently ignored; tests/unit/quality_gate/test_quality_gate.py locks
# this set against the schema.
_ALLOWED_EVIDENCE_FIELDS = frozenset({
    "checksum_sha256", "confidence", "coverage", "data_kind", "evidence_id", "fetched_at",
    "freshness", "is_fixture", "issued_at", "location", "reason", "source",
    "spatial_resolution_km", "valid_at", "variables", "warnings",
})
_FRESHNESS_STATUSES = frozenset({"fresh", "aging", "stale", "unknown"})
_COVERAGE_STATUSES = frozenset({"full", "partial", "none"})
_CONFIDENCES = frozenset({"low", "medium", "high"})


def _error(inputs: dict, reason: str) -> dict:
    return envelope("run_quality_gate", "error", inputs, [], reason, [],
                    overall="fail", checks=[], conflicts=[])


def _validate(evidence_list) -> str | None:
    """Return an error sentence for invalid input, or None when shape is usable.

    Provenance fields (source, valid_at, fetched_at) are deliberately NOT
    validated here: a missing/bad one is a provenance check failure (overall
    fail with offending ids), not an input-shape error. Everything the other
    checks read must be well-formed or the input is rejected.
    """
    if not isinstance(evidence_list, list):
        return "Invalid input: evidence_list must be a list of evidence objects."
    for i, ev in enumerate(evidence_list):
        if not isinstance(ev, dict):
            return f"Invalid input: evidence_list[{i}] is not an object."
        unknown = sorted(set(ev) - _ALLOWED_EVIDENCE_FIELDS)
        if unknown:
            return f"Invalid input: evidence_list[{i}] has unknown field(s): {', '.join(unknown)}."
        if not isinstance(ev.get("evidence_id"), str) or not ev["evidence_id"].strip():
            return f"Invalid input: evidence_list[{i}] has no valid evidence_id."
        fr = ev.get("freshness")
        if not isinstance(fr, dict) or fr.get("status") not in _FRESHNESS_STATUSES:
            return f"Invalid input: evidence_list[{i}] has invalid freshness.status."
        cov = ev.get("coverage")
        if not isinstance(cov, dict) or cov.get("status") not in _COVERAGE_STATUSES:
            return f"Invalid input: evidence_list[{i}] has invalid coverage.status."
        if ev.get("confidence") not in _CONFIDENCES:
            return f"Invalid input: evidence_list[{i}] has invalid confidence."
        if not isinstance(ev.get("is_fixture"), bool):
            return f"Invalid input: evidence_list[{i}] has no boolean is_fixture."
        variables = ev.get("variables")
        if not isinstance(variables, list) or not variables \
                or not all(isinstance(v, str) and v.strip() for v in variables):
            return f"Invalid input: evidence_list[{i}] has invalid variables."
    return None


def _summary(overall: str, checks: list[dict]) -> str:
    parts = ", ".join(f"{c['check']}={c['status']}" for c in checks)
    return f"Quality gate overall {overall}: {parts}."


def run_quality_gate(evidence_list=None, **extra) -> dict:
    """Run the quality gate over a list of evidence objects.

    Inputs:
        evidence_list: list of evidence dicts (contracts/schemas/evidence.schema.json
            shape). Unknown keyword arguments or unknown evidence fields are
            rejected as invalid input.
    Output:
        A dict validating against engine_io.schema.json#/$defs/QualityGateOutput:
        envelope plus overall (worst check), checks[] and conflicts[].
        status is "ok" when checks ran, "insufficient_data" for an empty list
        (overall fail; never an all-clear) and "error" for invalid input.
    Failure behaviour: never raises; unexpected engine errors become status error.
    """
    inputs = {"evidence_list": evidence_list}
    if extra:
        inputs.update(extra)
        return _error(inputs, f"Invalid input: unknown field(s): {', '.join(sorted(extra))}.")
    problem = _validate(evidence_list)
    if problem:
        return _error(inputs, problem)
    if not evidence_list:
        res = evaluate([])
        return envelope(
            "run_quality_gate", "insufficient_data", inputs, [],
            "No evidence was supplied, so data quality cannot be confirmed.", 
            ["An empty evidence list must not be read as 'all data passed'."],
            overall=res["overall"], checks=res["checks"], conflicts=res["conflicts"])
    try:
        res = evaluate(evidence_list)
    except Exception as exc:                      # never let a gate bug crash the chat
        log.exception("run_quality_gate failed")
        return _error({"evidence_count": len(evidence_list)},
                      f"Quality gate could not be computed ({type(exc).__name__}).")
    limitations = [f"{c['check']} ({c['status']}): {c['detail']}"
                   for c in res["checks"] if c["status"] in ("warn", "fail")]
    return envelope("run_quality_gate", "ok", inputs, [], _summary(res["overall"], res["checks"]),
                    limitations, overall=res["overall"], checks=res["checks"],
                    conflicts=res["conflicts"])
