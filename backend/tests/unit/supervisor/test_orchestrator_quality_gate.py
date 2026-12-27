"""Gate B wiring tests: build_response runs the T4 quality gate over tool
evidence and turns warn/fail limitations into caveats safely.

Run from backend/: pytest -q
"""
import asyncio
import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from app.config import settings
from app.llm import tool_registry
from app.schemas import Intent, QueryRequest
from app.supervisor import orchestrator
from app.supervisor.orchestrator import _collect_evidence, build_response, handle_query

ROOT = Path(__file__).resolve().parents[4]
FINAL = json.loads((ROOT / "contracts" / "schemas" / "final_response.schema.json").read_text(encoding="utf-8"))
T = "2026-12-05T06:00:00+05:30"
INTENT = Intent(kind="conditions", location_name="Mumbai", lat=18.94, lon=72.83, time_ist=T)


def final_errors(doc: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(FINAL).iter_errors(doc)]


def _by_name():
    """Mock ocean + weather results shaped like the real tool contract."""
    old = settings.use_mocks
    settings.use_mocks = True
    try:
        ocean = tool_registry.call_tool("get_ocean_conditions", lat=18.94, lon=72.83, time=T)
        weather = tool_registry.call_tool("get_weather_hazards", lat=18.94, lon=72.83, time=T)
    finally:
        settings.use_mocks = old
    return {"get_ocean_conditions": ocean, "get_weather_hazards": weather}


def test_clean_evidence_adds_no_quality_caveat():
    resp = build_response(INTENT, "en", _by_name())
    joined = " | ".join(resp.caveats)
    assert "quality gate failed" not in joined
    assert "Low confidence" not in joined
    assert final_errors(json.loads(resp.model_dump_json())) == []


def test_low_confidence_evidence_becomes_readable_caveat():
    by_name = _by_name()
    ev = by_name["get_ocean_conditions"]["evidence"][0]
    ev["confidence"] = "low"
    ev["reason"] = "Requested time is beyond the model window used for this fixture."
    resp = build_response(INTENT, "en", by_name)
    joined = " | ".join(resp.caveats)
    # The caveat names the check, the evidence id and the evidence's own reason.
    assert "uncertainty (warn): Low confidence in 1 of 2 evidence item(s)" in joined
    assert ev["evidence_id"] in joined
    assert "Requested time is beyond the model window used for this fixture." in joined
    assert final_errors(json.loads(resp.model_dump_json())) == []


def test_other_warn_fail_checks_are_surfaced_as_caveats():
    by_name = _by_name()
    by_name["get_ocean_conditions"]["evidence"][0]["freshness"]["status"] = "stale"
    resp = build_response(INTENT, "en", by_name)
    joined = " | ".join(resp.caveats)
    assert "freshness (fail)" in joined
    assert final_errors(json.loads(resp.model_dump_json())) == []


def test_duplicate_evidence_id_is_counted_once():
    by_name = _by_name()
    ev = by_name["get_ocean_conditions"]["evidence"][0]
    ev["confidence"] = "low"
    ev["reason"] = "Single model run."
    by_name["get_ocean_conditions"]["evidence"].append(copy.deepcopy(ev))
    by_name["extra_tool"] = {"evidence": [copy.deepcopy(ev)]}
    assert len(_collect_evidence(by_name)) == 2          # ocean + weather, duplicates dropped
    resp = build_response(INTENT, "en", by_name)
    joined = " | ".join(resp.caveats)
    assert "Low confidence in 1 of 2 evidence item(s)" in joined


def test_collect_evidence_ignores_malformed_results_and_evidence():
    ev = {"evidence_id": "ev_ok_1"}
    by_name = {
        "bad_error": {"error": "boom"},
        "bad_list": {"evidence": "not-a-list"},
        "bad_items": {"evidence": [None, "x", 3, {"no_id": 1}]},
        "good": {"evidence": [ev, {"evidence_id": "ev_ok_1"}, {"evidence_id": "ev_ok_2"}]},
    }
    assert _collect_evidence(by_name) == [{"no_id": 1}, ev, {"evidence_id": "ev_ok_2"}]


def test_quality_gate_exception_is_caught_and_becomes_caveat(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(orchestrator, "call_tool", boom)
    resp = build_response(INTENT, "en", _by_name())
    joined = " | ".join(resp.caveats)
    assert "quality gate failed: RuntimeError" in joined
    assert "secret internal detail" not in joined
    assert "waves" in resp.answer and final_errors(json.loads(resp.model_dump_json())) == []


def test_quality_gate_error_status_becomes_caveat(monkeypatch):
    monkeypatch.setattr(orchestrator, "call_tool",
                        lambda *a, **k: {"status": "error", "error": "bad evidence list"})
    resp = build_response(INTENT, "en", _by_name())
    assert "quality gate failed: bad evidence list" in " | ".join(resp.caveats)


def test_tool_failure_caveat_still_works_beside_quality_gate():
    by_name = _by_name()
    by_name["compute_risk"] = {"error": "boom"}
    resp = build_response(INTENT, "en", by_name)
    joined = " | ".join(resp.caveats)
    assert "compute_risk failed: boom" in joined
    assert "quality gate failed" not in joined


def test_handle_query_end_to_end_still_contract_valid():
    old = settings.use_mocks
    settings.use_mocks = True
    try:
        resp = asyncio.run(handle_query(QueryRequest(query="Marine conditions near Mumbai tomorrow 6 AM")))
    finally:
        settings.use_mocks = old
    assert "Mumbai" in resp.answer and "waves 1.2 m" in resp.answer
    assert final_errors(json.loads(resp.model_dump_json())) == []
