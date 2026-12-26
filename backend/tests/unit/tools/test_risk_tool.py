"""Tests for the public compute_risk tool and its end-to-end contract.

Why these matter: B calls compute_risk(lat, lon, time) and trusts its status,
evidence and model label. These tests prove every status is contract-valid and
that risk evidence still traces to real sources and official warnings.
"""
import asyncio
import copy
import json

import pytest

import app.tools as tools
import app.tools.risk as risk_module
from app.config import settings
from app.schemas import QueryRequest
from app.supervisor.orchestrator import handle_query
from conftest import WHEN, alert, contract_errors, make_warnings

MODEL_LABEL = "Proposed risk model - requires validation"


def checked_warnings(data_dir, alerts=None):
    """Write a fresh fixture warning list so weather status can be ok."""
    make_warnings(data_dir / "fixtures" / "warnings",
                  alerts if alerts is not None else [],
                  fetched="2026-12-06T10:00:00+05:30",
                  newest="2026-12-06T09:00:00+05:30")


# ---------- contract validation for ok / partial / insufficient_data / error ----------

def test_compute_risk_ok_is_contract_valid_and_traceable(data_dir):
    """An ok risk result validates against the contract and every factor traces to real evidence."""
    checked_warnings(data_dir)
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["function"] == "compute_risk" and out["status"] == "ok"
    assert out["model_label"] == MODEL_LABEL
    assert out["risk_level"] == "low" and out["risk_score"] == 0

    factors = {f["factor"]: f for f in out["factors"]}
    assert set(factors) == {"wave_height_m", "swell_height_m", "wind_speed_ms"}
    assert factors["wave_height_m"]["measurement"]["value"] == 1.2
    assert factors["swell_height_m"]["measurement"]["value"] == 0.5
    assert factors["wind_speed_ms"]["measurement"]["value"] == 5.0
    assert factors["wind_speed_ms"]["measurement"]["unit"] == "m/s"

    ev_ids = {e["evidence_id"] for e in out["evidence"]}
    assert len(out["evidence"]) == len(ev_ids) == 5
    for factor in out["factors"]:
        assert factor["measurement"]["value"] is None or set(factor["measurement"]["evidence_ids"]) <= ev_ids
    limits = " ".join(out["limitations"])
    for name in ("wave_period_s", "wind_gust_ms", "visibility_km", "rain_rate_mm_h", "current_speed_ms"):
        assert f"{name} is not scored: no official threshold adopted." in limits
    assert out["official_warning_override"] == {
        "applied": False, "warning_id": None, "model_level_before_override": None}
    json.dumps(out)   # every tool output must be JSON-serialisable


def test_compute_risk_partial_when_warning_confirmation_is_missing(data_dir):
    """A partial upstream result stays partial (risk never upgrades it to ok)."""
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "partial"            # engine must not upgrade partial to ok
    assert out["risk_level"] == "low" and len(out["factors"]) == 3
    assert any("could not be confirmed" in x for x in out["limitations"])
    assert "missing" in out["reason"].lower()


def test_compute_risk_all_factors_missing_is_insufficient_data_with_nulls(data_dir):
    """No scored factor gives insufficient_data with null level/score, not a guess."""
    out = tools.compute_risk(lat=18.5, lon=74.0, time=WHEN)   # inland, outside grids
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "insufficient_data"
    assert out["risk_level"] is None and out["risk_score"] is None and out["factors"] == []
    assert out["official_warning_override"]["applied"] is False
    assert "no scored factor" in out["reason"]


@pytest.mark.parametrize("kw", [
    dict(lat=18.5, lon=72.0, time="2026-12-06T06:00:00Z"),     # Z is not accepted
    dict(lat=18.5, lon=72.0, time="tomorrow"),
    dict(lat=95, lon=72.0, time=WHEN),
    dict(lat="abc", lon=72.0, time=WHEN),
])
def test_compute_risk_bad_input_returns_valid_error_envelope(data_dir, kw):
    """Bad coordinates/time return a contract-valid error envelope and never raise."""
    out = tools.compute_risk(**kw)
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "error" and out["risk_level"] is None and out["risk_score"] is None
    assert out["factors"] == [] and out["evidence"] == []
    assert out["model_label"] == MODEL_LABEL


def test_missing_warning_precedence_returns_error_envelope(data_dir, monkeypatch):
    """Missing precedence config fails closed as a contract-valid error, never a silent no-op (F1a)."""
    checked_warnings(data_dir)
    bad_rules = {k: v for k, v in risk_module.load_rules().items() if k != "warning_precedence"}
    monkeypatch.setattr(risk_module, "load_rules", lambda: bad_rules)
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "error"
    assert out["risk_level"] is None and out["risk_score"] is None and out["factors"] == []
    assert out["model_label"] == MODEL_LABEL


def test_malformed_warning_surfaces_as_a_limitation_in_the_tool(data_dir, monkeypatch):
    """A malformed warning from the weather tool becomes a visible limitation (F1a)."""
    checked_warnings(data_dir)
    real_weather = tools.get_weather_hazards

    def weather_with_bad_warning(**kw):
        res = copy.deepcopy(real_weather(**kw))
        res["active_warnings"].append({"warning_id": "w_malformed", "severity": "???"})
        return res

    monkeypatch.setattr(tools, "get_weather_hazards", weather_with_bad_warning)
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert any("w_malformed" in x and "unknown or missing severity" in x for x in out["limitations"])


def test_compute_risk_never_raises_if_a_facade_crashes(data_dir, monkeypatch):
    """A crashing upstream tool becomes an error envelope, keeping the chat alive."""
    def boom(**kwargs):
        raise RuntimeError("simulated connector crash")
    monkeypatch.setattr(tools, "get_ocean_conditions", boom)
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "error"
    assert "get_ocean_conditions failed" in out["reason"]


# ---------- facade use, evidence merge, official-warning precedence ----------

def test_compute_risk_calls_the_public_facade_functions(data_dir, monkeypatch):
    """Risk reuses the same public facade calls (cache/evidence parity with conditions)."""
    checked_warnings(data_dir)
    calls = []
    real_ocean, real_weather = tools.get_ocean_conditions, tools.get_weather_hazards

    def spy_ocean(**kw):
        calls.append(("ocean", kw))
        return real_ocean(**kw)

    def spy_weather(**kw):
        calls.append(("weather", kw))
        return real_weather(**kw)

    monkeypatch.setattr(tools, "get_ocean_conditions", spy_ocean)
    monkeypatch.setattr(tools, "get_weather_hazards", spy_weather)
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert out["status"] == "ok"
    assert [name for name, _ in calls] == ["ocean", "weather"]
    assert calls[0][1] == {"lat": 18.5, "lon": 72.0, "time": WHEN}
    assert calls[1][1] == {"lat": 18.5, "lon": 72.0, "time": WHEN}


def test_evidence_is_deduped_by_evidence_id(data_dir, monkeypatch):
    """Merged evidence from both tools is deduplicated by evidence_id."""
    checked_warnings(data_dir)
    ocean = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    weather = tools.get_weather_hazards(lat=18.5, lon=72.0, time=WHEN)
    weather = copy.deepcopy(weather)
    weather["evidence"].append(copy.deepcopy(ocean["evidence"][0]))   # duplicate evidence id

    monkeypatch.setattr(tools, "get_ocean_conditions", lambda **kw: copy.deepcopy(ocean))
    monkeypatch.setattr(tools, "get_weather_hazards", lambda **kw: copy.deepcopy(weather))
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    ids = [e["evidence_id"] for e in out["evidence"]]
    assert len(ids) == len(set(ids))
    assert set(ids) == {e["evidence_id"] for e in ocean["evidence"] + weather["evidence"]}


def test_active_official_warning_raises_the_risk_and_is_recorded(data_dir):
    """An active official warning raises risk and records the override and warning evidence."""
    checked_warnings(data_dir, [alert(
        identifier="IN-EXTREME-1", severity="Extreme", effective="2026-12-06T00:00:00+05:30",
        expires="2026-12-08T00:00:00+05:30", sent="2026-12-06T09:00:00+05:30",
        headline="Cyclonic storm warning along the Konkan coast")])
    out = tools.compute_risk(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["risk_level"] == "severe" and out["risk_score"] == 75
    assert out["official_warning_override"] == {
        "applied": True, "warning_id": "IN-EXTREME-1", "model_level_before_override": "low"}
    assert "IN-EXTREME-1" in out["reason"]
    assert any(e["data_kind"] == "official_warning" for e in out["evidence"])


def test_active_warning_without_any_factor_keeps_nulls_per_gate_a6(data_dir):
    """A warning with no usable factor keeps null risk per Gate A6 while evidence is kept."""
    checked_warnings(data_dir, [alert(
        identifier="IN-EXTREME-2", severity="Extreme", effective="2026-12-06T00:00:00+05:30",
        expires="2026-12-08T00:00:00+05:30", sent="2026-12-06T09:00:00+05:30",
        headline="Cyclonic storm warning along the Konkan coast")])
    out = tools.compute_risk(lat=18.5, lon=74.0, time=WHEN)
    assert contract_errors("RiskOutput", out) == []
    assert out["status"] == "insufficient_data"
    assert out["risk_level"] is None and out["risk_score"] is None
    assert out["official_warning_override"]["applied"] is False
    # The warning evidence is still in the union, but B reports the warning itself separately.
    assert any(e["data_kind"] == "official_warning" for e in out["evidence"])


# ---------- end-to-end through B's handle_query with fixtures + demo clock ----------

def test_risk_question_through_handle_query_with_fixtures(data_dir, monkeypatch):
    """A risk question through B must carry risk, warning override, evidence and the model caveat."""
    checked_warnings(data_dir, [alert(
        identifier="IN-EXTREME-RISK", severity="Extreme", effective="2026-12-06T00:00:00+05:30",
        expires="2026-12-08T00:00:00+05:30", sent="2026-12-06T09:00:00+05:30",
        headline="Cyclonic storm warning along the Konkan coast")])
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "demo_now_ist", "2026-12-06T08:00:00+05:30")
    monkeypatch.setattr(settings, "groq_api_key", "")
    resp = asyncio.run(handle_query(QueryRequest(query="What is the risk near Mumbai tomorrow 6 AM?")))
    data = json.loads(resp.model_dump_json())

    # Official warnings are the first content block (after answer/language), before risk.
    keys = list(data.keys())
    assert keys.index("warnings") < keys.index("risk")
    # F1b: the planner now runs get_weather_hazards for risk too, so active official
    # warnings surface at the top of the response (previously warnings was []).
    assert data["warnings"], "expected the active official warning at the top level"
    assert data["warnings"][0]["text"] == "Cyclonic storm warning along the Konkan coast"
    assert data["warnings"][0]["source"] == "IMD"
    assert data["warnings"][0]["severity"] == "severe_warning"
    assert any("SACHET" in e["source"] for e in data["evidence"])
    assert data["risk"] is not None and data["risk"]["function"] == "compute_risk"
    risk = data["risk"]
    assert risk["status"] in ("ok", "partial")
    assert risk["model_label"] == MODEL_LABEL
    assert risk["factors"] and risk["evidence"]
    assert risk["risk_level"] == "severe" and risk["risk_score"] == 75
    assert risk["official_warning_override"]["applied"] is True
    assert risk["official_warning_override"]["warning_id"] == "IN-EXTREME-RISK"
    assert any(e["data_kind"] == "official_warning" for e in risk["evidence"])
    assert any("requires validation" in c for c in data["caveats"])


@pytest.mark.parametrize("query,intent", [
    ("What is the PFZ near Mumbai tomorrow 6 AM?", "pfz"),
    ("Route from Mumbai to Goa tomorrow 6 AM", "route"),
])
def test_pfz_and_route_questions_show_official_warnings_first(data_dir, monkeypatch, query, intent):
    """F1b: pfz and route questions surface active official warnings before model output."""
    checked_warnings(data_dir, [alert(
        identifier=f"IN-EXTREME-{intent.upper()}", severity="Extreme",
        effective="2026-12-06T00:00:00+05:30", expires="2026-12-08T00:00:00+05:30",
        sent="2026-12-06T09:00:00+05:30",
        headline="Cyclonic storm warning along the Konkan coast")])
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "demo_now_ist", "2026-12-06T08:00:00+05:30")
    monkeypatch.setattr(settings, "groq_api_key", "")
    resp = asyncio.run(handle_query(QueryRequest(query=query)))
    data = json.loads(resp.model_dump_json())
    assert data["warnings"], f"{intent} question must show the active official warning"
    assert data["warnings"][0]["text"] == "Cyclonic storm warning along the Konkan coast"
    assert data["warnings"][0]["source"] == "IMD"
    assert data["warnings"][0]["severity"] == "severe_warning"
    keys = list(data.keys())
    assert keys.index("warnings") < keys.index("map_layers")
    assert any("SACHET" in e["source"] for e in data["evidence"])
