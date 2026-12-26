"""Uncertainty check for the evidence quality gate.

What it is
    Warns when any evidence object carries confidence `low`, quoting the
    evidence's own reason so the user sees why.

Why it exists
    T4 approved spec (26 Dec 2026): confidence low anywhere -> warn with the
    reason. Medium/high model forecasts are not flagged here (their model nature
    is already disclosed in the evidence reason).

Who calls it
    app.quality_gate.evaluate() through tools/quality.py -> run_quality_gate.

What it must never do
    Upgrade a low confidence to medium, or warn without naming the evidence
    and its reason.
"""
_CONF = ("low", "medium", "high")


def _ev_id(ev: dict) -> str:
    return str(ev.get("evidence_id", ""))


def check_uncertainty(evidence_list: list[dict]) -> dict:
    """Evaluate confidence levels for a non-empty list of evidence objects.

    Inputs: validated evidence dicts (confidence in low/medium/high, reason).
    Output: QualityCheck dict {check, status, detail, evidence_ids}.
    Failure behaviour: never raises; an unrecognised confidence is treated as
    low (warn) so it is disclosed rather than hidden.
    """
    low, low_ids, counts = [], [], {"low": 0, "medium": 0, "high": 0, "other": 0}
    for ev in evidence_list:
        ev_id = _ev_id(ev)
        conf = ev.get("confidence")
        if conf == "low":
            counts["low"] += 1
            low_ids.append(ev_id)
            reason = ev.get("reason")
            reason = reason.strip() if isinstance(reason, str) and reason.strip() else "no reason given"
            low.append(f"{ev_id} - {reason}")
        elif conf in ("medium", "high"):
            counts[conf] += 1
        else:
            counts["other"] += 1
            low_ids.append(ev_id)
            reason = ev.get("reason")
            reason = reason.strip() if isinstance(reason, str) and reason.strip() else "no reason given"
            low.append(f"{ev_id} - confidence={conf!r} (unrecognised; {reason})")

    if low:
        return {
            "check": "uncertainty", "status": "warn",
            "detail": (f"Low confidence in {len(low)} of {len(evidence_list)} evidence item(s): "
                       + "; ".join(low) + "."),
            "evidence_ids": low_ids,
        }
    return {
        "check": "uncertainty", "status": "pass",
        "detail": (f"No low-confidence evidence ({counts['medium']} medium, {counts['high']} high "
                   f"out of {len(evidence_list)} evidence item(s))."),
        "evidence_ids": [_ev_id(e) for e in evidence_list],
    }
