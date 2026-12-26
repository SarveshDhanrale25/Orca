"""Coverage check for the evidence quality gate.

What it is
    Summarises each evidence object's spatial/temporal coverage
    (`coverage.status`: full / partial / none) into a QualityCheck.

Why it exists
    A value can be complete for the grid cell it was taken from but still be a
    snapped substitute for the requested point. T4 approved spec (26 Dec 2026):
    full -> pass, partial -> warn (carrying the snapping note), none -> fail.

Who calls it
    app.quality_gate.evaluate() through tools/quality.py -> run_quality_gate.

What it must never do
    Hide a partial coverage note, treat none as pass, or invent a coverage
    fraction that the evidence did not provide.
"""
_RANK = {"pass": 0, "warn": 1, "fail": 2}
_OUTCOME = {"full": "pass", "partial": "warn", "none": "fail"}


def _ev_id(ev: dict) -> str:
    return str(ev.get("evidence_id", ""))


def check_coverage(evidence_list: list[dict]) -> dict:
    """Evaluate coverage for a non-empty list of evidence objects.

    Inputs: validated evidence dicts with coverage.status and optional
    coverage.note. Output: QualityCheck dict {check, status, detail, evidence_ids}.
    Failure behaviour: never raises; an unrecognised/missing coverage status is
    disclosed as a warning naming the evidence, never assumed full.
    """
    counts = {"pass": 0, "warn": 0, "fail": 0}
    ids = {"pass": [], "warn": [], "fail": []}
    partial_notes, none_ids, odd_ids = [], [], []
    for ev in evidence_list:
        ev_id = _ev_id(ev)
        cov = ev.get("coverage") if isinstance(ev.get("coverage"), dict) else {}
        raw = cov.get("status")
        outcome = _OUTCOME.get(raw, "warn")
        counts[outcome] += 1
        ids[outcome].append(ev_id)
        if raw in ("partial", "none"):
            note = cov.get("note")
            text = note.strip() if isinstance(note, str) and note.strip() else "no coverage note given"
            if raw == "partial":
                partial_notes.append(f"{ev_id} - {text}")
            else:
                none_ids.append(f"{ev_id} - {text}")
        elif raw not in _OUTCOME:
            odd_ids.append(ev_id)

    # Worst status that actually OCCURRED (count > 0): a zero-count fail must
    # never outrank a present pass.
    status = max(counts, key=lambda s: (counts[s] > 0, _RANK[s]))
    worst_ids = ids[status] if status != "pass" else [_ev_id(e) for e in evidence_list]
    parts = [f"Coverage: {counts['pass']} full/pass, {counts['warn']} partial/warn, "
             f"{counts['fail']} none/fail out of {len(evidence_list)} evidence item(s)."]
    if partial_notes:
        parts.append("Partial (snapping or gap): " + "; ".join(partial_notes) + ".")
    if none_ids:
        parts.append("No coverage: " + "; ".join(none_ids) + ".")
    if odd_ids:
        parts.append("Unrecognised coverage status (treated as warn): " + ", ".join(odd_ids) + ".")
    return {"check": "coverage", "status": status, "detail": " ".join(parts), "evidence_ids": worst_ids}
