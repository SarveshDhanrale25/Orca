"""Freshness check for the evidence quality gate.

What it is
    Classifies how old each evidence object is and summarises the worst status
    as a contract-shaped QualityCheck (`check: "freshness"`).

Why it exists
    Every answer must say whether its data is fresh, aging or stale. Frozen
    fixtures are not live data, so they pass freshness (their age says nothing)
    but must still be disclosed with a "demo data" note.

Who calls it
    app.quality_gate.evaluate() (through tools/quality.py -> run_quality_gate)
    and connectors via classify_freshness() in base_connector.build_evidence.

What it must never do
    Invent a freshness status, read the clock, or turn stale data into a pass.
    Missing/unrecognised statuses are disclosed as a warning, never silently
    treated as fresh.
"""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# T4 approved spec (26 Dec 2026): fresh/unknown-fixture -> pass, aging -> warn,
# stale -> fail. Freshness thresholds themselves live per source/connector
# (settings.cache_fresh_hours / cache_stale_hours); the gate only reads the
# status already recorded on the evidence.
_OUTCOME = {"fresh": "pass", "unknown": "pass", "aging": "warn", "stale": "fail"}
_RANK = {"pass": 0, "warn": 1, "fail": 2}


def classify_freshness(fetched_at: datetime, is_fixture: bool, now: datetime | None,
                       fresh_hours: float, stale_hours: float, ignore_age: bool = False) -> tuple[str, int | None]:
    """Returns (status, age_minutes).
    Fixtures are frozen on purpose, so their age says nothing: status 'unknown'."""
    if is_fixture or ignore_age:          # frozen or static data: its age says nothing
        return "unknown", None
    now = now or datetime.now(IST)
    age_h = (now - fetched_at).total_seconds() / 3600
    age_min = max(0, int(age_h * 60))
    if age_h <= fresh_hours:
        return "fresh", age_min
    if age_h <= stale_hours:
        return "aging", age_min
    return "stale", age_min


def _ev_id(ev: dict) -> str:
    return str(ev.get("evidence_id", ""))


def check_freshness(evidence_list: list[dict]) -> dict:
    """Evaluate freshness for a non-empty list of evidence objects.

    Inputs: validated evidence dicts (each has evidence_id, freshness.status,
    is_fixture). Output: QualityCheck dict {check, status, detail, evidence_ids}.
    Failure behaviour: never raises for missing/unknown fields; an unrecognised
    freshness status becomes a warning naming the affected evidence.
    """
    counts = {"pass": 0, "warn": 0, "fail": 0}
    ids = {"pass": [], "warn": [], "fail": []}
    demo_ids, static_ids, odd_ids = [], [], []
    for ev in evidence_list:
        ev_id = _ev_id(ev)
        fr = ev.get("freshness") if isinstance(ev.get("freshness"), dict) else {}
        raw = fr.get("status")
        outcome = _OUTCOME.get(raw, "warn")
        if raw == "unknown":
            if ev.get("is_fixture") is True:
                demo_ids.append(ev_id)          # frozen real data: not live, must be disclosed
            else:
                static_ids.append(ev_id)        # static/undated source: age not evaluated
        elif raw not in _OUTCOME:
            odd_ids.append(ev_id)
        counts[outcome] += 1
        ids[outcome].append(ev_id)

    # Worst status that actually OCCURRED (count > 0): a zero-count fail must
    # never outrank a present pass. Ties on rank are impossible (one rank each).
    status = max(counts, key=lambda s: (counts[s] > 0, _RANK[s]))
    worst_ids = ids[status] if status != "pass" else [_ev_id(e) for e in evidence_list]
    parts = [f"Freshness: {counts['pass']} pass (fresh/unknown), {counts['warn']} aging/warn, "
             f"{counts['fail']} stale/fail out of {len(evidence_list)} evidence item(s)."]
    if ids["warn"]:
        parts.append("Aging or unassessed: " + ", ".join(ids["warn"]) + ".")
    if ids["fail"]:
        parts.append("Stale: " + ", ".join(ids["fail"]) + ".")
    if demo_ids:
        parts.append("Demo data: frozen fixture evidence (is_fixture=true) is official data snapshot, "
                     "not live data: " + ", ".join(demo_ids) + ".")
    if static_ids:
        parts.append("Freshness not evaluated for static/undated evidence: " + ", ".join(static_ids) + ".")
    if odd_ids:
        parts.append("Unrecognised freshness status (treated as warn): " + ", ".join(odd_ids) + ".")
    return {"check": "freshness", "status": status, "detail": " ".join(parts), "evidence_ids": worst_ids}
